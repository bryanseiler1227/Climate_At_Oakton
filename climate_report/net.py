"""Small download helper with a disk cache and retries."""
import hashlib
import time
from pathlib import Path

import requests

CACHE = Path(__file__).resolve().parent.parent / ".cache"
HEADERS = {"User-Agent": "climate-report-generator/1.0 (github.com/bryanseiler1227/Climate_At_Oakton)"}


def fetch(url, params=None, max_age_days=30, timeout=120):
    """Return the body of a URL as text, from the cache when it is fresh enough."""
    CACHE.mkdir(exist_ok=True)
    full = requests.Request("GET", url, params=params).prepare().url
    path = CACHE / (hashlib.sha256(full.encode()).hexdigest()[:24] + ".txt")
    if path.exists() and time.time() - path.stat().st_mtime < max_age_days * 86400:
        return path.read_text(encoding="utf-8")
    error = None
    for attempt in range(3):
        try:
            r = requests.get(full, headers=HEADERS, timeout=timeout)
            r.raise_for_status()
            r.encoding = "utf-8"
            path.write_text(r.text, encoding="utf-8")
            return r.text
        except requests.RequestException as e:
            error = e
            status = getattr(e.response, "status_code", None)
            if status and 400 <= status < 500 and status != 429:
                break
            time.sleep(2 * (attempt + 1))
    raise ConnectionError(f"Could not download {url}: {error}") from error


def fetch_first(urls, **kw):
    """Try several mirrors of the same file in turn."""
    errors = []
    for u in urls:
        try:
            return fetch(u, **kw)
        except ConnectionError as e:
            errors.append(str(e))
    raise ConnectionError("\n".join(errors))
