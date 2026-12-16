from datetime import date
from finextract import FactIndex
from finextract.facts import FOREIGN_FORMS, PERIODIC_FORMS
from finextract.metrics import resolve

END = date(2025,12,31)
def document():
    def row(v, filed, form, accn):
        return {"val":v,"filed":filed,"form":form,"accn":accn,"end":END.isoformat()}
    return {"cik":1,"facts":{
        "us-gaap":{"Assets":{"units":{"USD":[row(100,"2026-02-01","10-K","a")]}}},
        "ifrs-full":{"Assets":{"units":{"USD":[row(200,"2026-03-01","20-F","b")]}}}}}

def test_taxonomy_collision_and_explicit_scope():
    forms = PERIODIC_FORMS | FOREIGN_FORMS
    i = FactIndex(document())
    assert i.get("Assets",END,forms=forms) is None
    s = i.select("Assets",END,forms=forms)
    assert s.status == "conflict" and {f.taxonomy for f in s.alternatives} == {"us-gaap","ifrs-full"}
    assert FactIndex(document(),taxonomy="us-gaap").get("Assets",END,forms=forms).value == 100
    assert FactIndex(document(),taxonomy="ifrs-full").get("Assets",END,forms=forms).value == 200
    assert resolve(FactIndex(document(),taxonomy="us-gaap"),"total_assets",END,forms=forms).fact.value == 100

def test_as_of_forms_and_taxonomy():
    i = FactIndex(document(),as_of=date(2026,2,15))
    assert i.forms_seen == {"10-K"}
    assert i.get("Assets",END,forms=PERIODIC_FORMS|FOREIGN_FORMS).value == 100

def test_instant_guard_not_bypassed():
    doc = document()
    doc["facts"]["us-gaap"]["Assets"]["units"]["USD"].append(
        {"val":100000,"filed":"2026-04-01","form":"10-K/A","accn":"c","end":END.isoformat()})
    i = FactIndex(doc,taxonomy="us-gaap")
    assert i.instants_on("Assets",END,unit="USD") == []
