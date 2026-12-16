"""Financial fact extraction and validation primitives."""
from .facts import Fact, FactIndex, Selection
from .sec import SECEdgarClient
from .validation import CheckResult, check_sum
from .audit import audit_filing
from .xbrl.models import Candidate, corroborate

__all__ = ["Fact", "FactIndex", "Selection", "Candidate", "corroborate", "SECEdgarClient", "CheckResult", "check_sum", "audit_filing"]
__version__ = "0.1.0.dev2"
