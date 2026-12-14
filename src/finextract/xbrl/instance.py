"""Primary candidates from a filing's XBRL instance document (the ``*_htm.xml`` file EDGAR extracts).

The instance holds each value already scaled and signed, with its context (entity, period,
dimensions), unit and declared precision. That is the metadata Company Facts and FSDS lack.
"""
from __future__ import annotations

import io
from datetime import date
from decimal import Decimal, InvalidOperation
from xml.etree import ElementTree as ET

from .models import Candidate
from .xml_safety import safe_xml_bytes

XBRLI = "http://www.xbrl.org/2003/instance"
XBRLDI = "http://xbrl.org/2006/xbrldi"
XSI_NIL = "{http://www.w3.org/2001/XMLSchema-instance}nil"
_STANDARD = (("http://fasb.org/us-gaap/", "us-gaap"), ("http://xbrl.sec.gov/dei/", "dei"),
             ("http://fasb.org/srt/", "srt"))


def _taxonomy(namespace: str, prefixes: dict[str, str]) -> str:
    normalized = namespace.replace("https://", "http://", 1) if namespace.startswith("https://") else namespace
    for start, name in _STANDARD:
        if normalized.startswith(start):
            return name
    if normalized.startswith("http://xbrl.ifrs.org/") and normalized.endswith("/ifrs-full"):
        return "ifrs-full"
    return prefixes.get(namespace, namespace)


def _qname(text: str, namespaces: dict[str, str]) -> tuple[str, str]:
    text = text.strip()
    prefix, sep, local = text.partition(":")
    if not sep:
        local, prefix = prefix, ""
    if not local or prefix not in namespaces or ":" in local:
        raise ValueError("Unknown QName")
    return namespaces[prefix], local

def _measure(text: str, namespaces: dict[str, str]) -> str:
    uri, local = _qname(text, namespaces)
    if uri == "http://www.xbrl.org/2003/iso4217" and len(local) == 3 and local.isupper():
        return local
    if uri == XBRLI and local in {"shares", "pure"}:
        return local
    raise ValueError("Unsupported unit measure")

def _unit(node: ET.Element, scopes) -> str:
    divide = node.find(f"{{{XBRLI}}}divide")
    def measure(nodes):
        if len(nodes) != 1:
            raise ValueError("Unsupported compound measure")
        return _measure(nodes[0].text or "", scopes[nodes[0]])
    if divide is None:
        return measure(node.findall(f"{{{XBRLI}}}measure"))
    top = measure(divide.findall(f"{{{XBRLI}}}unitNumerator/{{{XBRLI}}}measure"))
    bottom = measure(divide.findall(f"{{{XBRLI}}}unitDenominator/{{{XBRLI}}}measure"))
    return f"{top}/{bottom}"

def _context(node: ET.Element, scopes):
    identifier = node.find(f"{{{XBRLI}}}entity/{{{XBRLI}}}identifier")
    entity = None
    if identifier is not None and identifier.get("scheme", "").rstrip("/").lower() in {
            "http://www.sec.gov/cik", "https://www.sec.gov/cik"}:
        entity = (identifier.text or "").strip()
        if not entity.isdigit():
            entity = None
    members = []
    for member in node.iter(f"{{{XBRLDI}}}explicitMember"):
        dim = _qname(member.get("dimension", ""), scopes[member])
        val = _qname(member.text or "", scopes[member])
        members.append((f"{{{dim[0]}}}{dim[1]}", f"{{{val[0]}}}{val[1]}"))
    # Typed or non-dimensional context content cannot establish entity-wide scope.
    for wrapper in node.iter():
        if wrapper.tag in {f"{{{XBRLI}}}segment", f"{{{XBRLI}}}scenario"}:
            if any(child.tag != f"{{{XBRLDI}}}explicitMember" for child in wrapper):
                members.append(("unsupported_context_content", node.get("id", "")))
    period = node.find(f"{{{XBRLI}}}period")
    instant = period.findtext(f"{{{XBRLI}}}instant") if period is not None else None
    start = period.findtext(f"{{{XBRLI}}}startDate") if period is not None else None
    end = period.findtext(f"{{{XBRLI}}}endDate") if period is not None else None
    if instant:
        return entity, tuple(sorted(members)), None, date.fromisoformat(instant.strip())
    if start and end:
        a, b = date.fromisoformat(start.strip()), date.fromisoformat(end.strip())
        if a > b:
            return None
        return entity, tuple(sorted(members)), a, b
    return None


def instance_candidates(raw: bytes, *, cik: str, accession: str, form: str = "", filed: str = "") -> list[Candidate]:
    """Every numeric fact in the instance as a primary ``Candidate``. Nil and unparseable facts are skipped."""
    safe_xml_bytes(raw)
    prefixes: dict[str, str] = {}
    scopes = {}
    stack = [{}]
    pending = {}
    root = None
    for event, item in ET.iterparse(io.BytesIO(raw), events=("start-ns", "start", "end")):
        if event == "start-ns":
            prefix, uri = item
            pending[prefix] = uri
            prefixes.setdefault(uri, prefix)
        elif event == "start":
            if root is None:
                root = item
            current = stack[-1] | pending
            pending = {}
            stack.append(current)
            scopes[item] = current
        else:
            stack.pop()
    if root is None or root.tag != f"{{{XBRLI}}}xbrl":
        raise ValueError("Not an XBRL instance document")
    contexts = {}
    for node in root.findall(f"{{{XBRLI}}}context"):
        key = node.get("id")
        if not key or key in contexts:
            raise ValueError("Duplicate or missing context ID")
        try:
            contexts[key] = _context(node, scopes)
        except ValueError:
            contexts[key] = None
    units = {}
    for node in root.findall(f"{{{XBRLI}}}unit"):
        key = node.get("id")
        if not key or key in units:
            raise ValueError("Duplicate or missing unit ID")
        try:
            units[key] = _unit(node, scopes)
        except ValueError:
            units[key] = None
    document_period = None
    for node in root:
        if node.tag.endswith("}DocumentPeriodEndDate") and _taxonomy(node.tag[1:].split("}", 1)[0], prefixes) == "dei" and node.text:
            try:
                document_period = date.fromisoformat(node.text.strip()[:10])
            except ValueError:
                pass
    result = []
    for node in root:
        context = contexts.get(node.get("contextRef"))
        unit = units.get(node.get("unitRef"))
        if context is None or not unit or node.get(XSI_NIL) in {"true", "1"} or not node.tag.startswith("{"):
            continue
        namespace, concept = node.tag[1:].split("}", 1)
        entity, dimensions, start, end = context
        try:
            value = Decimal((node.text or "").strip())
            result.append(Candidate(
                source="instance", cik=str(cik), accession=accession, concept=concept,
                taxonomy=_taxonomy(namespace, prefixes), unit=unit, value=value, start=start, end=end,
                dimensions=dimensions, entity=entity, decimals=node.get("decimals"),
                context_id=node.get("contextRef"), document_period=document_period,
                form=form, filed=filed, namespace=namespace))
        except (InvalidOperation, ValueError):
            continue
    return result
