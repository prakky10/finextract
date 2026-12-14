"""Financial fact extraction and validation primitives."""
from .facts import Fact, FactIndex
from .sec import SECEdgarClient
from .validation import CheckResult, check_sum
from .xbrl.models import Candidate, corroborate

__all__ = ["Fact", "FactIndex", "Candidate", "corroborate", "SECEdgarClient", "CheckResult", "check_sum"]
__version__ = "0.1.0.dev1"
