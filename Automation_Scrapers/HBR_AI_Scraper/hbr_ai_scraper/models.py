from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ScrapedArticle:
    url: str
    title: str
    full_text: str


@dataclass(frozen=True)
class AIAnalysis:
    presentation_title: str
    detailed_summary: str
    reference_points: list[str]
    category: str

