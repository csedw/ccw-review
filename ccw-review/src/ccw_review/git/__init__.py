"""Git integration: diff extraction and repository abstraction."""

from .diff import DiffExtractor
from .repo import GitRepo

__all__ = [
    "DiffExtractor",
    "GitRepo",
]
