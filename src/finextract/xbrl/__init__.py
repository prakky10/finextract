"""Source adapters and corroboration primitives."""
from .models import Candidate, corroborate, corroborate_all
from .companyfacts import candidates
__all__ = ["Candidate", "corroborate", "corroborate_all", "candidates"]
