from __future__ import annotations

from urllib.error import URLError
from urllib.request import Request, urlopen


def url_accessible(url: str, timeout: int = 5) -> bool:
    try:
        req = Request(url, method="HEAD", headers={"User-Agent": "Mozilla/5.0"})
        with urlopen(req, timeout=timeout):
            return True
    except Exception:
        try:
            req = Request(url, method="GET", headers={"User-Agent": "Mozilla/5.0"})
            with urlopen(req, timeout=timeout):
                return True
        except (URLError, Exception):
            return False

