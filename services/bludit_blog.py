"""Read published blog articles from the separate Bludit writing space.

The existing Markdown articles remain available while the migration is tested.
Only the read-only Bludit API token is needed by this application.
"""

from __future__ import annotations

import json
import logging
import os
import threading
import time
from urllib.parse import urlencode
from urllib.request import Request, urlopen


_log = logging.getLogger(__name__)
_lock = threading.Lock()
_cache: dict[str, object] = {"key": None, "until": 0.0, "last_success": 0.0, "pages": []}


def trigger_scheduled_pages() -> None:
    """Run Bludit's normal boot, which its early-returning API skips.

    HEAD executes the PHP scheduler without transferring the page body or its
    images. The changing minute and no-cache headers avoid a cached response.
    The existing publication worker calls this once under its shared DB lock.
    """
    base_url = os.getenv("BLUDIT_BLOG_URL", "").rstrip("/")
    if not base_url.startswith("https://"):
        raise RuntimeError("Bludit HTTPS non configuré pour la planification")
    query = urlencode({"_fda_schedule_tick": int(time.time() // 60)})
    request = Request(
        f"{base_url}/?{query}", method="HEAD",
        headers={"Accept": "text/html", "User-Agent": "LesFousDAstroBlog/1.0",
                 "Cache-Control": "no-cache", "Pragma": "no-cache"},
    )
    try:
        with urlopen(request, timeout=4) as response:
            if response.status != 200:
                raise ValueError("unexpected Bludit scheduler response")
    except (OSError, ValueError):
        # Exceptions can contain a CMS URL; expose only a fixed safe message.
        raise RuntimeError("Déclenchement du planificateur Bludit indisponible") from None


def published_pages(*, fresh: bool = False) -> list[dict]:
    """Return Bludit's published pages, or an empty list if not configured.

    A short cache avoids an external request on every page view. If the CMS is
    briefly unavailable, the last successful result stays visible for up to
    one hour; the old Markdown articles still provide a fallback otherwise.
    """
    base_url = os.getenv("BLUDIT_BLOG_URL", "").rstrip("/")
    token = os.getenv("BLUDIT_BLOG_API_TOKEN", "")
    if not base_url or not token:
        if fresh:
            raise RuntimeError("Bludit non configuré")
        return []
    if not base_url.startswith("https://"):
        if fresh:
            raise RuntimeError("Bludit exige HTTPS")
        _log.warning("Bludit blog URL must use HTTPS")
        return []

    cache_key = (base_url, token)
    now = time.monotonic()
    with _lock:
        if not fresh and _cache["key"] == cache_key and now < _cache["until"]:
            return list(_cache["pages"])

        query = urlencode({"token": token, "numberOfItems": -1, "published": "true"})
        request = Request(
            f"{base_url}/api/pages?{query}",
            headers={"Accept": "application/json", "User-Agent": "LesFousDAstroBlog/1.0"},
        )
        try:
            with urlopen(request, timeout=4) as response:
                payload = json.load(response)
            if payload.get("status") != "0" or not isinstance(payload.get("data"), list):
                raise ValueError("unexpected Bludit API response")
            pages = [
                page for page in payload["data"]
                if isinstance(page, dict) and page.get("type") == "published"
            ]
        except (OSError, ValueError, TypeError) as exc:
            _log.warning("Bludit blog unavailable (%s)", type(exc).__name__)
            if fresh:
                # Automation must never mistake a failed or stale read for a
                # successful empty catalogue (especially during initialization).
                raise RuntimeError("Lecture fraîche de Bludit indisponible") from None
            if _cache["key"] == cache_key and now < _cache["last_success"] + 3600:
                _cache["until"] = now + 60
                return list(_cache["pages"])
            _cache.update({"key": cache_key, "until": now + 60, "last_success": 0.0, "pages": []})
            return []

        _cache.update({"key": cache_key, "until": now + 60, "last_success": now, "pages": pages})
        return list(pages)
