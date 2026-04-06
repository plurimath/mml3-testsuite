#!/usr/bin/env python3
"""
Scrape the full W3C MathML 3 testsuite.

Downloads all resources under https://www.w3.org/Math/testsuite/build/
by recursively crawling from the main overview page, following all
href/src links that stay within that base URL.
"""

import asyncio
import os
import re
import sys
import time
from urllib.parse import urljoin, urlparse

import aiohttp

BASE_URL = "https://www.w3.org/Math/testsuite/build/"
START_URLS = [
    "https://www.w3.org/Math/testsuite/build/main/overview.html",
    "https://www.w3.org/Math/testsuite/build/overview.html",
]
CONCURRENCY = 20
RETRY_ATTEMPTS = 3

# Regex to extract href="..." and src="..." from HTML
LINK_RE = re.compile(r'(?:href|src)\s*=\s*"([^"]+)"', re.IGNORECASE)

CRAWLABLE_EXTENSIONS = {".html", ".htm", ".xhtml", ".xml"}


def url_to_local_path(url: str) -> str:
    """Convert a URL to a local filesystem path relative to current directory."""
    parsed = urlparse(url)
    return parsed.path.lstrip("/")


def should_crawl(url: str) -> bool:
    """Check if a URL is within our target base and should be crawled."""
    return url.startswith(BASE_URL)


async def fetch(session: aiohttp.ClientSession, url: str, semaphore: asyncio.Semaphore) -> bytes | None:
    """Fetch a URL with retries. Returns bytes on success, None on failure."""
    for attempt in range(1, RETRY_ATTEMPTS + 1):
        async with semaphore:
            try:
                async with session.get(url, timeout=aiohttp.ClientTimeout(total=30)) as resp:
                    if resp.status == 200:
                        return await resp.read()
                    elif resp.status == 404:
                        return None
                    else:
                        if attempt < RETRY_ATTEMPTS:
                            await asyncio.sleep(1 * attempt)
                            continue
                        return None
            except Exception:
                if attempt < RETRY_ATTEMPTS:
                    await asyncio.sleep(1 * attempt)
                    continue
                return None
    return None


def extract_links(html: str, base_url: str) -> set[str]:
    """Extract all links from HTML content and resolve them against base URL."""
    links = set()
    for match in LINK_RE.finditer(html):
        raw = match.group(1)
        if raw.startswith(("javascript:", "mailto:", "#")):
            continue
        resolved = urljoin(base_url, raw)
        resolved = resolved.split("#")[0]
        links.add(resolved)
    return links


async def crawl(
    session: aiohttp.ClientSession,
    semaphore: asyncio.Semaphore,
    start_urls: list[str],
    base_dir: str = ".",
):
    """BFS crawl from start_urls, downloading everything within BASE_URL."""
    queue: list[str] = []
    visited: set[str] = set()
    downloaded = 0
    failed: list[str] = []
    skipped = 0

    for url in start_urls:
        if url not in visited:
            visited.add(url)
            queue.append(url)

    while queue:
        batch = queue[:]
        queue.clear()
        tasks_data = []

        for url in batch:
            local_path = url_to_local_path(url)
            full_path = os.path.join(base_dir, local_path)

            # Skip if already on disk with non-zero size
            if os.path.exists(full_path) and os.path.getsize(full_path) > 0:
                skipped += 1
                ext = os.path.splitext(full_path)[1].lower()
                if ext in CRAWLABLE_EXTENSIONS:
                    try:
                        with open(full_path, "r", encoding="utf-8", errors="replace") as f:
                            html = f.read()
                        for link in extract_links(html, url):
                            if should_crawl(link) and link not in visited:
                                visited.add(link)
                                queue.append(link)
                    except Exception:
                        pass
                continue

            tasks_data.append((url, local_path, full_path))

        async def download_one(url, local_path, full_path):
            nonlocal downloaded, failed
            data = await fetch(session, url, semaphore)
            if data is None:
                failed.append(url)
                return

            os.makedirs(os.path.dirname(full_path) or ".", exist_ok=True)
            with open(full_path, "wb") as f:
                f.write(data)
            downloaded += 1

            ext = os.path.splitext(full_path)[1].lower()
            if ext in CRAWLABLE_EXTENSIONS:
                try:
                    html = data.decode("utf-8", errors="replace")
                    for link in extract_links(html, url):
                        if should_crawl(link) and link not in visited:
                            visited.add(link)
                            queue.append(link)
                except Exception:
                    pass

            if (downloaded + skipped) % 100 == 0:
                elapsed = time.time() - start_time
                print(
                    f"  Progress: {downloaded} downloaded, {skipped} skipped, "
                    f"{len(queue)} queued, {elapsed:.1f}s",
                    end="\r",
                )

        await asyncio.gather(*[download_one(u, lp, fp) for u, lp, fp in tasks_data])

    return downloaded, skipped, failed


async def main():
    global start_time
    start_time = time.time()

    print(f"MathML 3 Testsuite Scraper")
    print(f"Base URL: {BASE_URL}")
    print(f"Concurrency: {CONCURRENCY}")
    print()

    semaphore = asyncio.Semaphore(CONCURRENCY)

    connector = aiohttp.TCPConnector(limit=CONCURRENCY)
    # Accept only gzip/deflate to avoid brotli issues
    headers = {"Accept-Encoding": "gzip, deflate"}
    async with aiohttp.ClientSession(connector=connector, headers=headers) as session:
        print("Starting crawl...")
        downloaded, skipped, failed = await crawl(session, semaphore, START_URLS)

    elapsed = time.time() - start_time
    print()
    print(f"\nDone in {elapsed:.1f}s")
    print(f"  Downloaded: {downloaded}")
    print(f"  Skipped (already on disk): {skipped}")
    print(f"  Failed: {len(failed)}")
    if failed:
        print(f"\nFailed URLs ({len(failed)}):")
        for url in failed[:20]:
            print(f"  {url}")
        if len(failed) > 20:
            print(f"  ... and {len(failed) - 20} more")


if __name__ == "__main__":
    start_time = time.time()
    asyncio.run(main())
