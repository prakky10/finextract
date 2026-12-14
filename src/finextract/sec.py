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

    def _download(self, url: str, accept: str = "application/json") -> bytes:
        request = Request(url, headers={"User-Agent": self._contact(), "Accept": accept,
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

    # ---- one filing's own files (instance document and calculation linkbase)

    def _filing_file(self, cik: str | int, accession: str, name: str, refresh: bool) -> bytes:
        key = _cik(cik)
        if not re.fullmatch(r"[0-9]{10}-[0-9]{2}-[0-9]{6}", accession):
            raise ValueError("Accession must look like 0000000000-00-000000")
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,119}", name) or ".." in name:
            raise ValueError("Unexpected filing file name")
        path = self.cache_dir / "filings" / key / accession / name
        if path.exists() and not refresh:
            return path.read_bytes()
        if self.offline:
            raise FileNotFoundError("Filing file is not available in offline cache")
        raw = self._download(
            f"https://www.sec.gov/Archives/edgar/data/{int(key)}/{accession.replace('-', '')}/{name}", accept="*/*")
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=path.parent)
        try:
            with os.fdopen(fd, "wb") as stream:
                stream.write(raw)
            os.replace(tmp, path)
        finally:
            Path(tmp).unlink(missing_ok=True)
        return raw

    def get_filing_files(self, cik: str | int, accession: str, *, refresh: bool = False) -> list[str]:
        """File names in the filing folder, from EDGAR's index.json."""
        listing = _decode(self._filing_file(cik, accession, "index.json", refresh))
        items = listing.get("directory", {}).get("item", [])
        return [str(item.get("name", "")) for item in items if isinstance(item, dict)]

    def get_instance(self, cik: str | int, accession: str, *, refresh: bool = False) -> bytes:
        """The filing's XBRL instance. Raises LookupError unless exactly one file qualifies."""
        return self._filing_file(cik, accession, pick_instance(self.get_filing_files(cik, accession, refresh=refresh)), refresh)

    def get_calculation(self, cik: str | int, accession: str, *, refresh: bool = False) -> bytes | None:
        """The filing's calculation linkbase, or None when the filer did not provide a separate one."""
        names = [n for n in self.get_filing_files(cik, accession, refresh=refresh) if n.lower().endswith("_cal.xml")]
        return self._filing_file(cik, accession, names[0], refresh) if len(names) == 1 else None


_NOT_INSTANCE = re.compile(r"(?i)(^FilingSummary\.xml$|^R[0-9]+\.xml$|_(cal|def|lab|pre)\.xml$)")


def pick_instance(names: list[str]) -> str:
    xml = [n for n in names if n.lower().endswith(".xml") and not _NOT_INSTANCE.search(n)]
    extracted = [n for n in xml if n.lower().endswith("_htm.xml")]  # inline XBRL filings
    chosen = extracted or xml
    if len(chosen) != 1:
        raise LookupError(f"Expected one XBRL instance, found {len(chosen)}")
    return chosen[0]
