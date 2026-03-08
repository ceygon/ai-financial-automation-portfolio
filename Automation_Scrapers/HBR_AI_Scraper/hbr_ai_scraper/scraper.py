from __future__ import annotations

import json
import time
from dataclasses import dataclass
from typing import Any, Iterable
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

from .utils import collapse_whitespace

DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/122.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "tr-TR,tr;q=0.9,en-US;q=0.7,en;q=0.6",
}

PAYWALL_MARKERS = (
    "ücretsiz üye",
    "sınırsız erişim",
    "blog erişimi",
    "dergi erişimi",
    "üyelik",
)

STOP_LINES = {
    "önerilen konular",
    "yazı boyutu",
    "yazdır",
    "içerikler",
    "son eklenenler",
    "en popülerler",
    "tüm konular",
    "hbr türkiye",
    "hakkında",
    "iletişim",
    "künye",
    "reklam",
    "gizlilik politikası",
}


@dataclass(frozen=True)
class TopicPage:
    url: str
    page_num: int


class RateLimitedSession:
    def __init__(self, session: requests.Session, delay_seconds: int, timeout_seconds: int):
        self.session = session
        self.delay_seconds = max(0, int(delay_seconds))
        self.timeout_seconds = int(timeout_seconds)
        self._last_request_at: float | None = None

    def get(self, url: str) -> requests.Response:
        if self._last_request_at is not None and self.delay_seconds > 0:
            elapsed = time.monotonic() - self._last_request_at
            wait = self.delay_seconds - elapsed
            if wait > 0:
                time.sleep(wait)
        resp = self.session.get(url, headers=DEFAULT_HEADERS, timeout=self.timeout_seconds)
        self._last_request_at = time.monotonic()
        resp.raise_for_status()
        return resp


def _text_from_html_fragment(fragment_html: str) -> str:
    soup = BeautifulSoup(fragment_html, "lxml")
    for bad in soup.select("script, style, noscript, svg, form, button, nav, aside"):
        bad.decompose()
    parts: list[str] = []
    for el in soup.select("h2, h3, h4, p, li"):
        txt = el.get_text(" ", strip=True)
        if txt and txt.casefold() not in STOP_LINES:
            parts.append(txt)
    if not parts:
        parts = [s for s in soup.stripped_strings if s.casefold() not in STOP_LINES]
    return collapse_whitespace("\n\n".join(parts))


class HBRScraper:
    def __init__(
        self,
        base_url: str,
        delay_seconds: int = 2,
        timeout_seconds: int = 30,
        hbr_cookie: str | None = None,
    ):
        self.base_url = base_url.rstrip("/")
        session = requests.Session()
        if hbr_cookie:
            session.cookies.set(
                "next-auth.session-token",
                hbr_cookie,
                domain="hbrturkiye.com",
            )
        self.http = RateLimitedSession(session, delay_seconds=delay_seconds, timeout_seconds=timeout_seconds)

    def topic_page(self, topic_path: str, page_num: int) -> TopicPage:
        topic_path = (topic_path or "").strip()
        if not topic_path.startswith("/"):
            topic_path = "/" + topic_path
        topic_path = topic_path.rstrip("/")
        return TopicPage(url=f"{self.base_url}{topic_path}/sayfa-{page_num}", page_num=page_num)

    def fetch_html(self, url: str) -> str:
        resp = self.http.get(url)
        resp.encoding = resp.apparent_encoding or resp.encoding
        return resp.text

    def extract_next_data(self, html: str) -> dict[str, Any] | None:
        soup = BeautifulSoup(html, "lxml")
        node = soup.select_one("script#__NEXT_DATA__")
        if node is None:
            return None
        raw = (node.string or node.get_text() or "").strip()
        if not raw:
            return None
        try:
            loaded = json.loads(raw)
            return loaded if isinstance(loaded, dict) else None
        except json.JSONDecodeError:
            return None

    def is_paywall_partial(self, html: str) -> bool:
        lowered = (html or "").casefold()
        return any(marker in lowered for marker in PAYWALL_MARKERS)

    def extract_canonical(self, html: str) -> str | None:
        soup = BeautifulSoup(html, "lxml")
        link = soup.select_one("link[rel='canonical']")
        if link and link.get("href"):
            return str(link["href"]).strip()
        return None

    def _extract_links_from_next_data(self, next_data: dict[str, Any] | None) -> set[str]:
        if not next_data:
            return set()
        found: set[str] = set()

        def walk(value: Any) -> None:
            if isinstance(value, dict):
                for k, v in value.items():
                    if isinstance(v, str) and k.lower() in {"url", "slug", "href", "path"}:
                        if v.startswith("http"):
                            found.add(v)
                        elif v.startswith("/"):
                            found.add(urljoin(self.base_url, v))
                    walk(v)
            elif isinstance(value, list):
                for item in value:
                    walk(item)

        walk(next_data.get("props", {}))
        return found

    def _is_valid_article_url(self, abs_url: str) -> bool:
        if not abs_url.startswith(self.base_url):
            return False
        parsed = urlparse(abs_url)
        path = parsed.path or ""
        if not path or path == "/":
            return False
        if "/konu/" in path or "/sayfa-" in path or "/etiket/" in path:
            return False
        if any(path.lower().endswith(ext) for ext in (".jpg", ".jpeg", ".png", ".webp", ".gif", ".pdf")):
            return False
        segments = [s for s in path.split("/") if s]
        allowed_sections = {"blog", "dergi", "fikir", "rakam", "tuyo", "video"}
        if len(segments) >= 2 and segments[0] in allowed_sections:
            return True
        # Bazı içerikler kök altında slug olabilir; uzun slug'ları kabul et.
        if len(segments) == 1 and len(segments[0]) > 20:
            return True
        return False

    def extract_article_links(self, html: str) -> list[str]:
        soup = BeautifulSoup(html, "lxml")
        links: set[str] = set()

        for a in soup.select("main a[href], article a[href], a[href]"):
            href = (a.get("href") or "").strip()
            if not href or href.startswith("#") or href.startswith("javascript:") or href.startswith("mailto:"):
                continue
            abs_url = urljoin(self.base_url + "/", href).split("#", 1)[0]
            if self._is_valid_article_url(abs_url):
                links.add(abs_url)

        next_data = self.extract_next_data(html)
        for candidate in self._extract_links_from_next_data(next_data):
            clean = candidate.split("#", 1)[0]
            if self._is_valid_article_url(clean):
                links.add(clean)

        return sorted(links)

    def _extract_content_from_next_data(self, next_data: dict[str, Any] | None) -> str:
        if not next_data:
            return ""
        props = next_data.get("props", {})
        page_props = props.get("pageProps", {}) if isinstance(props, dict) else {}
        post = page_props.get("post", {}) if isinstance(page_props, dict) else {}
        content = post.get("content", "") if isinstance(post, dict) else ""
        if not isinstance(content, str) or not content.strip():
            return ""
        return _text_from_html_fragment(content)

    def parse_article(self, html: str, url: str) -> tuple[str, str]:
        soup = BeautifulSoup(html, "lxml")
        article = soup.find("article") or soup.select_one("main article") or soup.select_one("main") or soup

        title = ""
        h1 = article.find("h1") if hasattr(article, "find") else None
        if h1 and h1.get_text(strip=True):
            title = h1.get_text(" ", strip=True)
        if not title:
            title_tag = soup.find("title")
            title = title_tag.get_text(" ", strip=True) if title_tag else url

        html_text = _text_from_html_fragment(str(article))
        next_data_text = self._extract_content_from_next_data(self.extract_next_data(html))

        # Hydration sonrası tam metin NEXT_DATA'da daha zengin olabilir.
        full_text = next_data_text if len(next_data_text.split()) > len(html_text.split()) else html_text
        return title, full_text

    def iter_topic_article_urls(
        self,
        topic_path: str,
        start_page: int,
        end_page: int,
    ) -> Iterable[tuple[TopicPage, list[str]]]:
        for p in range(start_page, end_page + 1):
            page = self.topic_page(topic_path, p)
            html = self.fetch_html(page.url)
            yield page, self.extract_article_links(html)

