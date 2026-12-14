"""SEC EDGAR JSON client without an embedded contact identity."""
from __future__ import annotations
import json
import os
import re
import tempfile
import time
from decimal import Decimal
from pathlib import Path
from threading import Lock
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener

_LOCK = Lock()
_LAST = 0.0
_MAX_BYTES = 100_000_000

class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

def _throttle():
    global _LAST
    with _LOCK:
        time.sleep(max(0, 0.5 - (time.monotonic() - _LAST)))
        _LAST = time.monotonic()

def _cik(value: str | int) -> str:
    if isinstance(value, bool) or not re.fullmatch(r"[0-9]{1,10}", str(value)) or int(value) == 0:
        raise ValueError("CIK must be a positive identifier of up to 10 digits")
    return str(value).zfill(10)

def _decode(raw: bytes) -> dict:
    data = json.loads(raw, parse_float=Decimal)
    if not isinstance(data, dict):
        raise ValueError("Expected a JSON object")
    return data

class SECEdgarClient:
    """Public SEC APIs; offline cache requires no contact.

    Two request starts per second per process. Coordinate limits across processes.
    Cached responses are reused until explicitly refreshed.
    """
    def __init__(self, *, user_agent: str | None = None, cache_dir: str | Path | None = None,
                 offline: bool = False, timeout: float = 30):
        self.user_agent = user_agent
        self.cache_dir = Path(cache_dir) if cache_dir is not None else Path.home() / ".cache" / "finextract" / "sec"
        self.offline = offline
        self.timeout = timeout

    def _contact(self) -> str:
        contact = (self.user_agent or os.environ.get("SEC_USER_AGENT", "")).strip()
        if not re.search(r"[^\s@]+@[^\s@]+\.[^\s@]+", contact) or "\r" in contact or "\n" in contact:
            raise ValueError("Set SEC_USER_AGENT to your application name and your real contact email.")
        return contact

    def _download(self, url: str) -> bytes:
        request = Request(url, headers={"User-Agent": self._contact(), "Accept": "application/json",
                                        "Accept-Encoding": "identity"})
        opener = build_opener(_NoRedirect())
        for attempt in range(3):
            _throttle()
            try:
                with opener.open(request, timeout=self.timeout) as response:
                    raw = response.read(_MAX_BYTES + 1)
                if len(raw) > _MAX_BYTES:
                    raise ValueError("SEC response exceeds size limit")
                return raw
            except HTTPError as exc:
                if exc.code not in (429, 500, 502, 503, 504) or attempt == 2:
                    raise
                retry = exc.headers.get("Retry-After", "")
                delay = max(2 ** (attempt + 1), int(retry) if retry.isdigit() else 0)
                if delay > 60:
                    raise
                time.sleep(delay)
            except URLError:
                if attempt == 2:
                    raise
                time.sleep(2 ** (attempt + 1))
        raise RuntimeError("SEC request failed")

    def _fetch(self, kind: str, cik: str | int, refresh: bool) -> dict:
        key = _cik(cik)
        path = self.cache_dir / f"{kind}_{key}.json"
        if path.exists() and not refresh:
            data = _decode(path.read_bytes())
            if _cik(data.get("cik", "")) != key:
                raise ValueError("Cached CIK does not match request")
            return data
        if self.offline:
            raise FileNotFoundError("SEC response is not available in offline cache")
        endpoint = {"companyfacts": "api/xbrl/companyfacts", "submissions": "submissions"}[kind]
        raw = self._download(f"https://data.sec.gov/{endpoint}/CIK{key}.json")
        data = _decode(raw)
        if _cik(data.get("cik", "")) != key:
            raise ValueError("SEC response CIK does not match request")
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=path.parent)
        try:
            with os.fdopen(fd, "wb") as stream:
                stream.write(raw)
            os.replace(tmp, path)
        finally:
            Path(tmp).unlink(missing_ok=True)
        return data

    def get_company_facts(self, cik: str | int, *, refresh: bool = False) -> dict:
        return self._fetch("companyfacts", cik, refresh)

    def get_submissions(self, cik: str | int, *, refresh: bool = False) -> dict:
        return self._fetch("submissions", cik, refresh)
