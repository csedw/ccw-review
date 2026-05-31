"""Git repository abstraction using gitpython."""

import logging
from pathlib import Path
from typing import Optional

from git import InvalidGitRepositoryError, Repo

logger = logging.getLogger(__name__)


class GitRepo:
    """Wrapper around gitpython.Repo for ccw-review's needs.

    Provides:
    - Repository validation
    - Diff file listing
    - Staged file listing
    - Branch and commit information
    """

    def __init__(self, path: str | Path):
        """Open a git repository at the given path.

        Args:
            path: Path to the git repository (or any directory within it).

        Raises:
            InvalidGitRepositoryError: If the path is not in a git repository.
        """
        self._path = Path(path).resolve()
        try:
            self._repo = Repo(str(self._path), search_parent_directories=True)
            self._git_dir = Path(self._repo.git_dir)
            self._working_dir = Path(self._repo.working_dir)
        except InvalidGitRepositoryError:
            raise InvalidGitRepositoryError(
                f"Not a git repository: {self._path}. "
                "Use 'ccw-review scan' for non-git directories."
            )

    @property
    def working_dir(self) -> Path:
        """The repository's working tree root."""
        return self._working_dir

    @property
    def repo(self) -> Repo:
        """The underlying gitpython Repo object."""
        return self._repo

    def is_git_repo(self) -> bool:
        """Check if the path is within a git repository."""
        return True  # Constructor would have raised otherwise

    def get_diff_files(self, target: str = "HEAD~1") -> list[str]:
        """Get list of files changed between HEAD and target.

        Args:
            target: Git reference to diff against. Default: HEAD~1 (last commit).

        Returns:
            List of relative file paths that were changed.
        """
        try:
            diff_index = self._repo.commit(target).diff(self._repo.head.commit)
        except Exception as e:
            logger.error("Failed to compute diff against %s: %s", target, e)
            return []

        files: list[str] = []
        for diff_item in diff_index:
            # Handle renamed files
            if diff_item.renamed:
                files.append(diff_item.b_path)
            elif diff_item.a_path:
                files.append(diff_item.a_path)

        return sorted(set(files))

    def get_staged_files(self) -> list[str]:
        """Get list of files in the staging area.

        Returns:
            List of relative file paths that are staged.
        """
        try:
            diff_index = self._repo.index.diff("HEAD")
        except Exception as e:
            logger.error("Failed to compute staged diff: %s", e)
            return []

        files: list[str] = []
        for diff_item in diff_index:
            if diff_item.a_path:
                files.append(diff_item.a_path)

        # Also check untracked files that are staged
        try:
            diff_untracked = self._repo.index.diff(None)
            for diff_item in diff_untracked:
                if diff_item.a_path:
                    files.append(diff_item.a_path)
        except Exception:
            pass

        return sorted(set(files))

    def get_current_branch(self) -> str:
        """Get the name of the current branch.

        Returns:
            Branch name, or 'HEAD' if in detached head state.
        """
        try:
            return self._repo.active_branch.name
        except TypeError:
            # Detached HEAD
            return "HEAD"

    def get_commit_hash(self, ref: str = "HEAD") -> str:
        """Get the full commit hash for a reference.

        Args:
            ref: Git reference. Default: HEAD.

        Returns:
            Full 40-character commit hash.
        """
        try:
            return self._repo.commit(ref).hexsha
        except Exception:
            return "unknown"

    def get_short_hash(self, ref: str = "HEAD", length: int = 8) -> str:
        """Get a short commit hash.

        Args:
            ref: Git reference. Default: HEAD.
            length: Number of characters. Default: 8.

        Returns:
            Short commit hash.
        """
        full = self.get_commit_hash(ref)
        return full[:length]

    def resolve_path(self, relative_path: str) -> Path:
        """Convert a repo-relative path to an absolute path.

        Args:
            relative_path: Path relative to the repository root.

        Returns:
            Absolute path.
        """
        return self._working_dir / relative_path
