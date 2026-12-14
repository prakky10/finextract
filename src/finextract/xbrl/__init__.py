"""Source adapters and corroboration primitives."""
from .models import Candidate, corroborate
from .companyfacts import candidates
__all__ = ["Candidate", "corroborate", "candidates"]
