"""Bounded UTF-8 XML parsing for untrusted local SEC documents."""
from xml.etree import ElementTree as ET

MAX_XML_BYTES = 100_000_000

def safe_xml_bytes(raw: bytes) -> bytes:
    if len(raw) > MAX_XML_BYTES:
        raise ValueError("XML document exceeds size limit")
    # Reject UTF-16/32 and other encodings rather than letting declarations bypass
    # byte-level DTD checks. The SEC fixtures and supported documents use UTF-8.
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError("Only UTF-8 XML is supported") from exc
    if "\x00" in text or "<!DOCTYPE" in text.upper() or "<!ENTITY" in text.upper():
        raise ValueError("DTD, entities and NUL characters are refused")
    import re
    declaration = re.match(r"\s*<\?xml[^?]*encoding\s*=\s*(['\"])([^'\"]+)\1", text, re.I)
    if declaration and declaration.group(2).lower() not in {"utf-8", "utf8", "us-ascii"}:
        raise ValueError("Unsupported XML encoding declaration")
    return raw

def safe_root(raw: bytes) -> ET.Element:
    return ET.fromstring(safe_xml_bytes(raw))
