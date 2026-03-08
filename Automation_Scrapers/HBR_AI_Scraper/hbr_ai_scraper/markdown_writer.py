from __future__ import annotations

from pathlib import Path
from typing import Any

from .models import AIAnalysis, ScrapedArticle
from .utils import ensure_dir, first_n_words, sanitize_filename, safe_join


CATEGORY_DIRS: dict[str, str] = {
    "Stratejik Yönetim": "Stratejik_Yonetim",
    "İnsani Yetkinlikler": "Insani_Yetkinlikler",
    "Operasyonel Verimlilik": "Operasyonel_Verimlilik",
    "Ajantik Sistemler": "Ajantik_Sistemler",
    "Sektörel Çözümler": "Sektorel_Cozumler",
}


def category_to_dir(category: str) -> str:
    return CATEGORY_DIRS.get(category, "Diger")


def _normalize_analysis(analysis: AIAnalysis | dict[str, Any]) -> dict[str, Any]:
    if isinstance(analysis, dict):
        return {
            "presentation_title": str(analysis.get("presentation_title", "")).strip(),
            "detailed_summary": str(
                analysis.get("detailed_summary")
                or analysis.get("summary")
                or ""
            ).strip(),
            "reference_points": analysis.get("reference_points")
            or analysis.get("quotes")
            or [],
            "category": str(analysis.get("category", "")).strip(),
        }
    return {
        "presentation_title": analysis.presentation_title,
        "detailed_summary": analysis.detailed_summary,
        "reference_points": analysis.reference_points,
        "category": analysis.category,
    }


def build_markdown(article: ScrapedArticle, analysis: AIAnalysis | dict[str, Any]) -> str:
    normalized = _normalize_analysis(analysis)
    snapshot = first_n_words(article.full_text, 500)
    refs_raw = normalized["reference_points"]
    if not isinstance(refs_raw, list):
        refs_raw = [str(refs_raw)]
    refs_list = [str(r).strip() for r in refs_raw if str(r).strip()]
    refs = "\n".join([f"- {r}" for r in refs_list]) if refs_list else "- (bulunamadı)"

    return "\n".join(
        [
            f"# {normalized['presentation_title'] or article.title}",
            "",
            f"Original Title: {article.title}",
            "",
            f"Source URL: {article.url}",
            "",
            "Executive Summary:",
            "",
            normalized["detailed_summary"],
            "",
            "Reference Points:",
            "",
            refs,
            "",
            "Full Content Snapshot:",
            "",
            snapshot.strip(),
            "",
        ]
    )


def write_markdown(output_dir: str | Path, analysis: AIAnalysis | dict[str, Any], article: ScrapedArticle) -> Path:
    normalized = _normalize_analysis(analysis)
    base = ensure_dir(output_dir)
    cat_dir = ensure_dir(safe_join(base, category_to_dir(normalized["category"])))

    fname = sanitize_filename(normalized["presentation_title"] or article.title)
    out_path = safe_join(cat_dir, f"{fname}.md")

    # Aynı isim varsa sonuna numara ekle
    i = 2
    while out_path.exists():
        out_path = safe_join(cat_dir, f"{fname} ({i}).md")
        i += 1

    out_path.write_text(build_markdown(article, normalized), encoding="utf-8")
    return out_path

