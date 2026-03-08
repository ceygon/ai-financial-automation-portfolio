from __future__ import annotations

import json
import logging
import re
import time
from dataclasses import dataclass

import requests

from .models import ScrapedArticle

ALLOWED_CATEGORIES = [
    "Stratejik Yönetim",
    "İnsani Yetkinlikler",
    "Operasyonel Verimlilik",
    "Ajantik Sistemler",
    "Sektörel Çözümler",
]


class AIError(Exception):
    pass


@dataclass(frozen=True)
class AIClientConfig:
    provider: str
    gemini_api_key: str | None = None
    gemini_model: str = "gemini-2.0-flash"
    openai_api_key: str | None = None
    openai_model: str = "gpt-4.1-mini"
    max_chunk_tokens: int = 1800
    retry_count: int = 3
    timeout_seconds: int = 120


def _approx_token_count(text: str) -> int:
    # Güvenli tarafta kalmak için kaba yaklaşım (TR+EN metinde yeterli).
    return max(1, len(text) // 4)


def _chunk_by_tokens(text: str, max_tokens: int) -> list[str]:
    words = text.split()
    chunks: list[str] = []
    curr: list[str] = []
    curr_tokens = 0
    for w in words:
        wt = _approx_token_count(w + " ")
        if curr and curr_tokens + wt > max_tokens:
            chunks.append(" ".join(curr))
            curr = [w]
            curr_tokens = wt
        else:
            curr.append(w)
            curr_tokens += wt
    if curr:
        chunks.append(" ".join(curr))
    return chunks


def _extract_json(text: str) -> dict:
    text = (text or "").strip()
    if not text:
        raise AIError("AI boş yanıt döndürdü.")
    fenced = re.search(r"```(?:json)?\s*(\{[\s\S]*?\})\s*```", text, re.IGNORECASE)
    if fenced:
        return json.loads(fenced.group(1))
    start = text.find("{")
    end = text.rfind("}")
    if start >= 0 and end > start:
        return json.loads(text[start : end + 1])
    return json.loads(text)


class AIClient:
    def __init__(self, cfg: AIClientConfig):
        self.cfg = cfg
        self.session = requests.Session()

    def _call_with_retry(self, prompt: str) -> str:
        last_error = "unknown"
        for i in range(self.cfg.retry_count):
            try:
                return self._call_once(prompt)
            except Exception as e:  # pragma: no cover
                last_error = str(e)
                logging.warning("AI retry %s/%s", i + 1, self.cfg.retry_count)
                time.sleep(2**i)
        raise AIError(f"AI çağrısı başarısız: {last_error}")

    def _call_once(self, prompt: str) -> str:
        provider = (self.cfg.provider or "").lower().strip()
        if provider == "gemini":
            return self._call_gemini(prompt)
        if provider == "openai":
            return self._call_openai(prompt)
        raise AIError(f"Bilinmeyen AI sağlayıcı: {provider}")

    def _call_gemini(self, prompt: str) -> str:
        if not self.cfg.gemini_api_key:
            raise AIError("GEMINI_API_KEY eksik.")
        endpoint = f"https://generativelanguage.googleapis.com/v1beta/models/{self.cfg.gemini_model}:generateContent"
        response = self.session.post(
            endpoint,
            params={"key": self.cfg.gemini_api_key},
            json={
                "contents": [{"role": "user", "parts": [{"text": prompt}]}],
                "generationConfig": {"temperature": 0.2},
            },
            timeout=self.cfg.timeout_seconds,
        )
        if response.status_code >= 400:
            raise AIError(f"Gemini API hatası: {response.status_code} - {response.text[:300]}")
        data = response.json()
        try:
            return data["candidates"][0]["content"]["parts"][0]["text"]
        except Exception as e:
            raise AIError(f"Gemini yanıt parse edilemedi: {e}")

    def _call_openai(self, prompt: str) -> str:
        if not self.cfg.openai_api_key:
            raise AIError("OPENAI_API_KEY eksik.")
        response = self.session.post(
            "https://api.openai.com/v1/chat/completions",
            headers={"Authorization": f"Bearer {self.cfg.openai_api_key}"},
            json={
                "model": self.cfg.openai_model,
                "temperature": 0.2,
                "messages": [
                    {"role": "system", "content": "Titiz bir iş ve sosyal analiz asistanısın."},
                    {"role": "user", "content": prompt},
                ],
            },
            timeout=self.cfg.timeout_seconds,
        )
        if response.status_code >= 400:
            raise AIError(f"OpenAI API hatası: {response.status_code} - {response.text[:300]}")
        data = response.json()
        return data["choices"][0]["message"]["content"]

    def _map_prompt(self, chunk: str, idx: int, total: int) -> str:
        return (
            f"Bu metin bir makalenin {idx}/{total} parçası.\n"
            "5-7 madde halinde; yönetim, iş etkisi, teknoloji ve sosyolojik yansımaları çıkar.\n"
            "Sadece maddeler döndür.\n\n"
            f"METİN:\n{chunk}"
        )

    def _reduce_prompt(self, title: str, url: str, mapped_notes: list[str]) -> str:
        joined = "\n\n".join(mapped_notes)
        return (
            "Aşağıdaki parça özetlerinden tek bir nihai çıktı üret.\n"
            "Yönetim (IT/Business) ve sosyolojik perspektifi birlikte kullan.\n"
            "Kategori sadece şu listeden bir tanesi olsun:\n"
            f"{ALLOWED_CATEGORIES}\n\n"
            "Sadece geçerli JSON döndür:\n"
            "{\n"
            '  "presentation_title": "...",\n'
            '  "detailed_summary": "300-400 kelime",\n'
            '  "reference_points": ["...", "..."],\n'
            '  "category": "Stratejik Yönetim"\n'
            "}\n\n"
            f"Original Title: {title}\n"
            f"Source URL: {url}\n\n"
            f"MAP NOTLARI:\n{joined}"
        )

    def _fallback_analysis(self, article: ScrapedArticle) -> dict:
        sentences = re.split(r"(?<=[.!?])\s+", article.full_text.strip())
        sentences = [s.strip() for s in sentences if s.strip()]
        summary = " ".join(sentences[:18]).strip()
        if len(summary.split()) < 280:
            summary = " ".join(sentences[:28]).strip()
        if len(summary.split()) > 420:
            summary = " ".join(summary.split()[:400])

        quotes: list[str] = []
        for s in sentences:
            if len(s.split()) >= 10:
                quotes.append(s)
            if len(quotes) == 5:
                break
        if not quotes:
            quotes = sentences[:3]

        text_l = article.full_text.casefold()
        if any(k in text_l for k in ("strateji", "rekabet", "liderlik", "yönetim")):
            category = "Stratejik Yönetim"
        elif any(k in text_l for k in ("yetkinlik", "insan", "çalışan", "kültür", "toplum")):
            category = "İnsani Yetkinlikler"
        elif any(k in text_l for k in ("verimlilik", "operasyon", "süreç", "otomasyon")):
            category = "Operasyonel Verimlilik"
        elif any(k in text_l for k in ("ajan", "agent", "otonom", "çoklu ajan")):
            category = "Ajantik Sistemler"
        else:
            category = "Sektörel Çözümler"

        return {
            "presentation_title": f"{article.title} - Yönetim ve Toplum Perspektifi",
            "detailed_summary": summary or article.full_text[:2000],
            "reference_points": [q for q in quotes[:5]],
            "category": category,
        }

    def analyze(self, article: ScrapedArticle) -> dict:
        words = len(article.full_text.split())
        if words < 120:
            raise AIError("Metin çok kısa; tam içerik olmayabilir.")

        try:
            chunks = _chunk_by_tokens(article.full_text, self.cfg.max_chunk_tokens)
            logging.info("AI MapReduce chunk sayısı: %s", len(chunks))

            mapped: list[str] = []
            for i, ch in enumerate(chunks, start=1):
                mapped.append(self._call_with_retry(self._map_prompt(ch, i, len(chunks))).strip())

            reduced = self._call_with_retry(self._reduce_prompt(article.title, article.url, mapped))
            data = _extract_json(reduced)
        except AIError:
            logging.warning("AI servis hatası nedeniyle yerel fallback analiz kullanılıyor.")
            data = self._fallback_analysis(article)

        category = str(data.get("category", "")).strip()
        category_match = next((c for c in ALLOWED_CATEGORIES if c.casefold() == category.casefold()), None)
        if not category_match:
            raise AIError(f"Geçersiz kategori: {category}")

        title = str(data.get("presentation_title", "")).strip() or article.title
        summary = str(data.get("detailed_summary", "")).strip()
        refs = data.get("reference_points", [])
        if not isinstance(refs, list):
            refs = [str(refs)]
        refs = [str(x).strip() for x in refs if str(x).strip()][:5]

        if not summary:
            raise AIError("AI summary boş döndü.")

        return {
            "presentation_title": title,
            "detailed_summary": summary,
            "reference_points": refs,
            "category": category_match,
        }
