"""Bola Nossa - scraper, enrichment, and publishing for football championships."""

__version__ = "7.5.1"
__author__ = "André Arruda"
__email__ = "kazzttor@gmail.com"

__all__ = ["main", "__version__"]


def __getattr__(name):
    if name == "main":
        from .cli import main
        return main
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
