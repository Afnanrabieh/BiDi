"""BiDi UI Checker -- detection of RTL/LTR directionality problems in web UI.

Phase 1 vertical slice: the pipeline runs end to end, with BD-DIR-002 as the
only implemented rule. See docs/MVP_REQUIREMENTS.md for scope.
"""

__version__ = "0.1.0"

from .sourcemap import Attribute, SourceMap, Span

__all__ = ["Attribute", "SourceMap", "Span", "__version__"]
