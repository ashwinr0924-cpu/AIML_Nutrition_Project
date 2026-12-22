"""PS15. Synthetic adult profiles only. Output is never approval."""
from .service import recommend, recheck_day, load_catalogue

__all__ = ["recommend", "recheck_day", "load_catalogue"]
