"""Public Python interface. Analysis never executes Luau."""

from .analyzer import analyze
from .rules import RULES, Finding, Rule

__all__ = ["RULES", "Finding", "Rule", "analyze"]
__version__ = "1.0.0"
