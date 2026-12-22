"""Polite, cached client for the public Open Library JSON APIs.

Every response is stored on disk under ``data/cache`` keyed by the request
URL, so a second run of the same command makes no network requests at all.

No API key is needed. The client identifies itself with a generic
User-Agent and never sends any personal details.
"""

from __future__ import annotations

import hashlib
import json
import random
import time
from pathlib import Path
from urllib.parse import urlencode

USER_AGENT = "library-record-matcher/0.1 (research project)"
BASE_URL = "https://openlibrary.org"


class OpenLibraryClient:
    """GET JSON from Open Library with a disk cache, a rate limit and retries."""

    def __init__(self, cache_dir, requests_per_second=1.0, offline=False, max_retries=6):
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.min_interval = 1.0 / float(requests_per_second)
        self.offline = offline
        self.max_retries = max_retries
        self._last_request = 0.0
        self._session = None
        self.network_requests = 0
        self.cache_hits = 0

    def _cache_path(self, url):
        digest = hashlib.sha1(url.encode("utf-8")).hexdigest()
        return self.cache_dir / (digest + ".json")

    def get_json(self, path, params=None):
        url = BASE_URL + path
        if params:
            url += "?" + urlencode(params)
        cache_file = self._cache_path(url)
        if cache_file.exists():
            self.cache_hits += 1
            with open(cache_file, encoding="utf-8") as fh:
                return json.load(fh)["body"]
        if self.offline:
            raise RuntimeError("offline mode and no cached response for " + url)
        body = self._download(url)
        tmp = cache_file.with_suffix(".tmp")
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump({"url": url, "body": body}, fh)
        tmp.replace(cache_file)
        return body

    def _download(self, url):
        import requests  # imported here so the offline code paths need no network library

        if self._session is None:
            self._session = requests.Session()
            self._session.headers.update({"User-Agent": USER_AGENT, "Accept": "application/json"})
        delay = 2.0
        last_error = None
        for _attempt in range(self.max_retries):
            wait = self.min_interval - (time.monotonic() - self._last_request)
            if wait > 0:
                time.sleep(wait)
            self._last_request = time.monotonic()
            self.network_requests += 1
            try:
                response = self._session.get(url, timeout=60)
            except requests.RequestException as exc:
                last_error = repr(exc)
            else:
                if response.status_code == 200:
                    return response.json()
                last_error = "HTTP %d" % response.status_code
                if response.status_code not in (429, 500, 502, 503, 504):
                    raise RuntimeError("%s for %s" % (last_error, url))
                retry_after = response.headers.get("Retry-After", "")
                if retry_after.isdigit():
                    delay = max(delay, float(retry_after))
            time.sleep(delay)
            delay = min(delay * 2, 60.0)
        raise RuntimeError("gave up after %d tries (%s): %s" % (self.max_retries, last_error, url))


def find_works(client, subject, wanted):
    """Return up to ``wanted`` works for a subject, each with its edition keys.

    Only works that Open Library says have at least two editions are asked for.
    """
    works = []
    page = 1
    page_size = min(100, wanted)
    while len(works) < wanted:
        body = client.get_json(
            "/search.json",
            {
                "q": 'subject:"%s" AND edition_count:[2 TO *]' % subject,
                "fields": "key,title,edition_count,edition_key",
                "limit": page_size,
                "page": page,
            },
        )
        docs = body.get("docs", [])
        if not docs:
            break
        for doc in docs:
            keys = doc.get("edition_key") or []
            if len(keys) >= 2:
                works.append({"work": doc["key"], "edition_keys": keys})
        page += 1
    return works[:wanted]


def fetch_editions(client, edition_keys, batch_size=100, progress=None):
    """Fetch full edition records in batches. Returns {edition_key: record}."""
    edition_keys = list(edition_keys)
    out = {}
    for start in range(0, len(edition_keys), batch_size):
        batch = edition_keys[start : start + batch_size]
        body = client.get_json(
            "/api/books",
            {
                "bibkeys": ",".join("OLID:" + key for key in batch),
                "jscmd": "details",
                "format": "json",
            },
        )
        for bibkey, value in body.items():
            details = value.get("details")
            if details:
                out[bibkey.split(":", 1)[1]] = details
        if progress:
            progress(min(start + batch_size, len(edition_keys)), len(edition_keys))
    return out


def collect_raw_editions(client, subjects, works_per_subject, max_editions_per_work, seed=0, log=print):
    """Pick works across subjects, sample editions of each, download the records.

    Returns a list of raw Open Library edition records (dicts).
    """
    chosen = {}  # work key -> sampled edition keys
    for subject in subjects:
        found = find_works(client, subject, works_per_subject)
        new = 0
        for work in found:
            if work["work"] in chosen:
                continue
            keys = sorted(set(work["edition_keys"]))
            if len(keys) > max_editions_per_work:
                rng = random.Random("%s|%s" % (seed, work["work"]))
                keys = sorted(rng.sample(keys, max_editions_per_work))
            chosen[work["work"]] = keys
            new += 1
        log("  subject %-22s %3d works found, %3d new" % (subject, len(found), new))

    wanted = []
    seen = set()
    for work in sorted(chosen):
        for key in chosen[work]:
            if key not in seen:
                seen.add(key)
                wanted.append(key)
    log("  %d works chosen, %d edition records to fetch" % (len(chosen), len(wanted)))

    def progress(done, total):
        if done == total or done % 2000 == 0:
            log("  fetched %d / %d edition records" % (done, total))

    details = fetch_editions(client, wanted, progress=progress)
    return [details[key] for key in wanted if key in details]
