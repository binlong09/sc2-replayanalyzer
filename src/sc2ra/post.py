"""POST a report to the sc2ra web app's /api/ingest endpoint (stdlib only)."""
from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any


class PostError(Exception):
    pass


def post_report(url: str, payload: dict[str, Any], token: str | None = None,
                timeout_s: float = 30.0) -> dict[str, Any]:
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=body, method="POST")
    req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            text = resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", errors="replace")[:300]
        raise PostError(f"HTTP {e.code} from {url}: {detail}") from e
    except urllib.error.URLError as e:
        raise PostError(f"cannot reach {url}: {e.reason}") from e
    try:
        return json.loads(text)
    except ValueError:
        raise PostError(f"non-JSON response from {url}: {text[:200]}")
