from __future__ import annotations

import argparse
import logging
import time
from pathlib import Path

from .ai import AIClient, AIClientConfig, AIError
from .config import AppConfig
from .markdown_writer import write_markdown
from .models import ScrapedArticle
from .scraper import HBRScraper
from .storage import Storage
from .utils import ensure_dir, sha256_text


def _setup_logging(log_file: str) -> None:
    root = logging.getLogger()
    root.setLevel(logging.INFO)

    fmt = logging.Formatter("%(asctime)s | %(levelname)s | %(message)s")
    file_handler = logging.FileHandler(log_file, encoding="utf-8")
    file_handler.setFormatter(fmt)
    stream_handler = logging.StreamHandler()
    stream_handler.setFormatter(fmt)

    for h in list(root.handlers):
        root.removeHandler(h)
    root.addHandler(file_handler)
    root.addHandler(stream_handler)


def _retry_fetch(scraper: HBRScraper, url: str, retries: int = 3) -> str:
    last_error = "unknown"
    for i in range(retries):
        try:
            return scraper.fetch_html(url)
        except Exception as e:
            last_error = str(e)
            logging.warning("Fetch retry %s/%s: %s", i + 1, retries, url)
            time.sleep(2**i)
    raise RuntimeError(f"Fetch başarısız: {last_error}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="hbr_ai_scraper.cli",
        description="HBR Türkiye tam metin kazıma + AI analiz + kategori bazlı Markdown arşivleme",
    )
    parser.add_argument("--topic-path", required=True, help='Örn: "/konu/yapay-zeka"')
    parser.add_argument("--start-page", type=int, default=1)
    parser.add_argument("--end-page", type=int, default=1)
    parser.add_argument("--max-articles", type=int, default=0, help="0 = limitsiz")
    parser.add_argument("--no-ai", action="store_true")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--delay", type=int, default=None)
    parser.add_argument("--timeout", type=int, default=None)
    parser.add_argument("--base-url", default=None)
    parser.add_argument("--output-dir", default=None)
    parser.add_argument("--data-dir", default=None)
    parser.add_argument("--log-file", default=None)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    cfg = AppConfig.load()

    base_url = (args.base_url or cfg.base_url).rstrip("/")
    delay = cfg.request_delay_seconds if args.delay is None else int(args.delay)
    timeout = cfg.http_timeout_seconds if args.timeout is None else int(args.timeout)
    output_dir = args.output_dir or cfg.output_dir
    data_dir = args.data_dir or cfg.data_dir
    log_file = args.log_file or cfg.log_file

    ensure_dir(output_dir)
    ensure_dir(data_dir)
    _setup_logging(log_file)

    logging.info("Başlatıldı. base_url=%s topic=%s pages=%s-%s", base_url, args.topic_path, args.start_page, args.end_page)

    storage = Storage(Path(data_dir) / "scraper.db")
    scraper = HBRScraper(
        base_url=base_url,
        delay_seconds=delay,
        timeout_seconds=timeout,
        hbr_cookie=cfg.hbr_cookie,
    )

    ai_client: AIClient | None = None
    if not args.no_ai:
        ai_client = AIClient(
            AIClientConfig(
                provider=cfg.ai_provider,
                gemini_api_key=cfg.gemini_api_key,
                gemini_model=cfg.gemini_model,
                openai_api_key=cfg.openai_api_key,
                openai_model=cfg.openai_model,
                max_chunk_tokens=1800,
                retry_count=3,
                timeout_seconds=max(120, timeout),
            )
        )

    attempted = 0
    done = 0
    ai_done = 0
    try:
        for page, links in scraper.iter_topic_article_urls(args.topic_path, args.start_page, args.end_page):
            logging.info("Sayfa %s: %s link", page.page_num, len(links))
            for raw_url in links:
                if args.max_articles and attempted >= args.max_articles:
                    logging.info("max-articles limitine ulaşıldı: %s", args.max_articles)
                    logging.info("Bitti attempted=%s done=%s ai_done=%s", attempted, done, ai_done)
                    return 0

                storage.upsert_discovered(raw_url)
                attempted += 1
                current_url = raw_url
                try:
                    html = _retry_fetch(scraper, raw_url, retries=3)
                    canonical = scraper.extract_canonical(html)
                    if canonical:
                        current_url = canonical
                        storage.upsert_discovered(current_url)

                    title, full_text = scraper.parse_article(html, current_url)
                    word_count = len(full_text.split())
                    if scraper.is_paywall_partial(html) and word_count < 500:
                        storage.mark_failed(current_url, status="paywalled", error=f"Paywall/partial içerik ({word_count} kelime)")
                        logging.warning("Paywall partial: %s", current_url)
                        continue

                    if word_count < 120:
                        storage.mark_failed(current_url, status="partial", error=f"Çok kısa içerik: {word_count} kelime")
                        logging.warning("Çok kısa içerik: %s (%s kelime)", current_url, word_count)
                        continue

                    content_hash = sha256_text(full_text)
                    old_hash = storage.get_content_hash(current_url)
                    if old_hash == content_hash and not args.force:
                        logging.info("İçerik değişmedi, atlandı: %s", current_url)
                        continue

                    storage.mark_scraped(current_url, source_title=title, content_hash=content_hash)
                    done += 1

                    if ai_client is None:
                        continue

                    article = ScrapedArticle(url=current_url, title=title, full_text=full_text)
                    analysis = ai_client.analyze(article)
                    md_path = write_markdown(output_dir=output_dir, analysis=analysis, article=article)
                    storage.mark_analyzed(
                        current_url,
                        ai_title=analysis["presentation_title"],
                        category=analysis["category"],
                        md_path=str(md_path),
                    )
                    ai_done += 1
                    logging.info("AI + Markdown başarılı: %s -> %s", current_url, md_path)

                except AIError as e:
                    storage.mark_failed(current_url, status="ai_error", error=str(e))
                    logging.error("AI hatası: %s | %s", current_url, e)
                except Exception as e:
                    storage.mark_failed(current_url, status="failed", error=str(e))
                    logging.error("Genel hata: %s | %s", current_url, e)

        logging.info("Bitti attempted=%s done=%s ai_done=%s", attempted, done, ai_done)
        return 0
    finally:
        storage.close()


if __name__ == "__main__":
    raise SystemExit(main())
