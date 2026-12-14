"""Financial fact extraction and validation primitives."""
from .facts import Fact, FactIndex, Selection
from .sec import SECEdgarClient
from .validation import CheckResult, check_sum
from .xbrl.models import Candidate, corroborate

__all__ = ["Fact", "FactIndex", "Selection", "Candidate", "corroborate", "SECEdgarClient", "CheckResult", "check_sum"]
__version__ = "0.1.0.dev1"
