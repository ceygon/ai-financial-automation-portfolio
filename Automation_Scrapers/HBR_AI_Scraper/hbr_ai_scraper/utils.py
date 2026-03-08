from __future__ import annotations

import datetime as dt
import hashlib
import os
import re
from pathlib import Path


def utc_now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def ensure_dir(path: str | Path) -> Path:
    p = Path(path)
    p.mkdir(parents=True, exist_ok=True)
    return p


_FILENAME_BAD_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1F]+')
_FILENAME_SPACES = re.compile(r"\s+")


def sanitize_filename(name: str, max_len: int = 120) -> str:
    name = name.strip()
    name = _FILENAME_BAD_CHARS.sub(" ", name)
    name = _FILENAME_SPACES.sub(" ", name).strip()
    if not name:
        name = "untitled"
    if len(name) > max_len:
        name = name[:max_len].rstrip()
    return name


def collapse_whitespace(text: str) -> str:
    text = text.replace("\u00a0", " ")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def first_n_words(text: str, n: int) -> str:
    words = text.split()
    if len(words) <= n:
        return text.strip()
    return " ".join(words[:n]).strip()


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8", errors="ignore")).hexdigest()


def safe_join(base_dir: str | Path, *parts: str) -> Path:
    base = Path(base_dir).resolve()
    p = base.joinpath(*parts).resolve()
    if os.path.commonpath([str(base), str(p)]) != str(base):
        raise ValueError("Güvenli olmayan path birleştirme denemesi.")
    return p

