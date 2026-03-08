from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

from .utils import ensure_dir, utc_now_iso


SCHEMA = """
CREATE TABLE IF NOT EXISTS articles (
  url TEXT PRIMARY KEY,
  source_title TEXT,
  ai_title TEXT,
  category TEXT,
  md_path TEXT,
  status TEXT NOT NULL,
  error TEXT,
  content_hash TEXT,
  discovered_at TEXT NOT NULL,
  scraped_at TEXT,
  analyzed_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_articles_status ON articles(status);
CREATE INDEX IF NOT EXISTS idx_articles_category ON articles(category);
"""


@dataclass(frozen=True)
class ArticleRecord:
    url: str
    status: str
    source_title: str | None = None
    ai_title: str | None = None
    category: str | None = None
    md_path: str | None = None
    error: str | None = None
    content_hash: str | None = None
    discovered_at: str | None = None
    scraped_at: str | None = None
    analyzed_at: str | None = None


class Storage:
    def __init__(self, db_path: Path):
        self.db_path = db_path
        ensure_dir(db_path.parent)
        self.conn = sqlite3.connect(str(db_path))
        self.conn.row_factory = sqlite3.Row
        self._init()

    def close(self) -> None:
        self.conn.close()

    def _init(self) -> None:
        self.conn.executescript(SCHEMA)
        self.conn.commit()

    def upsert_discovered(self, url: str) -> None:
        now = utc_now_iso()
        self.conn.execute(
            """
            INSERT INTO articles(url, status, discovered_at)
            VALUES(?, 'discovered', ?)
            ON CONFLICT(url) DO NOTHING
            """,
            (url, now),
        )
        self.conn.commit()

    def mark_scraped(self, url: str, source_title: str | None, content_hash: str) -> None:
        now = utc_now_iso()
        self.conn.execute(
            """
            UPDATE articles
            SET status='scraped', source_title=?, content_hash=?, scraped_at=?
            WHERE url=?
            """,
            (source_title, content_hash, now, url),
        )
        self.conn.commit()

    def mark_analyzed(self, url: str, ai_title: str, category: str, md_path: str) -> None:
        now = utc_now_iso()
        self.conn.execute(
            """
            UPDATE articles
            SET status='done', ai_title=?, category=?, md_path=?, analyzed_at=?, error=NULL
            WHERE url=?
            """,
            (ai_title, category, md_path, now, url),
        )
        self.conn.commit()

    def mark_failed(self, url: str, status: str, error: str) -> None:
        self.conn.execute(
            """
            UPDATE articles
            SET status=?, error=?
            WHERE url=?
            """,
            (status, error[:2000], url),
        )
        self.conn.commit()

    def reset_to_discovered(self, url: str) -> None:
        self.conn.execute(
            """
            UPDATE articles
            SET status='discovered', error=NULL
            WHERE url=?
            """,
            (url,),
        )
        self.conn.commit()

    def get_status(self, url: str) -> str | None:
        row = self.conn.execute("SELECT status FROM articles WHERE url=?", (url,)).fetchone()
        return None if row is None else str(row["status"])

    def get_content_hash(self, url: str) -> str | None:
        row = self.conn.execute("SELECT content_hash FROM articles WHERE url=?", (url,)).fetchone()
        if row is None:
            return None
        val = row["content_hash"]
        return None if val is None else str(val)

    def iter_by_status(self, statuses: Iterable[str]) -> list[ArticleRecord]:
        status_list = list(statuses)
        if not status_list:
            return []
        placeholders = ",".join(["?"] * len(status_list))
        rows = self.conn.execute(
            f"SELECT * FROM articles WHERE status IN ({placeholders}) ORDER BY discovered_at ASC",
            tuple(status_list),
        ).fetchall()
        out: list[ArticleRecord] = []
        for r in rows:
            out.append(
                ArticleRecord(
                    url=r["url"],
                    status=r["status"],
                    source_title=r["source_title"],
                    ai_title=r["ai_title"],
                    category=r["category"],
                    md_path=r["md_path"],
                    error=r["error"],
                    content_hash=r["content_hash"],
                    discovered_at=r["discovered_at"],
                    scraped_at=r["scraped_at"],
                    analyzed_at=r["analyzed_at"],
                )
            )
        return out

