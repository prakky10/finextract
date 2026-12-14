"""Financial fact extraction and validation primitives."""
from .facts import Fact, FactIndex
from .xbrl.models import Candidate, corroborate

__all__ = ["Fact", "FactIndex", "Candidate", "corroborate"]
__version__ = "0.1.0.dev0"
