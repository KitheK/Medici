"""Which of the user's facts share words with a posting. No model and no network."""

from medici.resume.relevance.compare import (
    Fit,
    ItemFit,
    PointFit,
    compare,
    could_leave_out,
    has_facts,
)

__all__ = ["Fit", "ItemFit", "PointFit", "compare", "could_leave_out", "has_facts"]
