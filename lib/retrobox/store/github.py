"""Content that is a whole repository of GitHub: the RetroBat bezels and Retrobox's shaders.

Each one is a store with one package, the last commit of the repository, which
goes to a directory of Retrobox. Its version is the commit, so any other commit
is an update.
"""

from __future__ import annotations

import os
import re
import urllib.error
import urllib.request
from typing import TYPE_CHECKING, Final

from retrobox.paths import _DECORATIONS_DEF_DIR, _SHADERS_DIR

from .catalog import Package
from .extract import Layout
from .state import STORE_CACHE_DIR
from .store import Store, StoreError
from .transport import USER_AGENT

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

GITHUB_ENV: Final = "RETROBOX_GITHUB"
_DEFAULT_GITHUB: Final = "https://github.com"
_TIMEOUT_SECONDS: Final = 15
_COMMIT: Final = re.compile(r"[0-9a-f]{40}")
_SHORT_COMMIT: Final = 7


class GitHubStore(Store):
    """A repository of GitHub as a package."""

    name = "retrobox"

    def __init__(  # pylint: disable=too-many-arguments
        self,
        repository: str,
        target: Path,
        *,
        group: str,
        description: str,
        report: Callable[[str, int], None] | None = None,
    ) -> None:
        owner, self.package = repository.split("/")
        github = os.environ.get(GITHUB_ENV) or _DEFAULT_GITHUB
        super().__init__(
            f"{github}/{repository}",
            layout=Layout({"": target}, top=""),
            cache=STORE_CACHE_DIR / self.package,
            report=report,
        )
        self._owner = owner
        self._group = group
        self._description = description

    def refresh(self) -> None:
        """Ask for the last commit: the archive of HEAD redirects to the one of the commit."""
        request = urllib.request.Request(  # noqa: S310
            self._url("archive/HEAD.tar.gz"), headers={"User-Agent": USER_AGENT}, method="HEAD"
        )
        try:
            with urllib.request.urlopen(request, timeout=_TIMEOUT_SECONDS) as response:  # noqa: S310
                commit = _COMMIT.search(response.url)
        except (urllib.error.URLError, OSError) as error:
            raise StoreError(f"cannot reach {self.repository}: {error}") from error
        if commit is None:
            raise StoreError(f"{self.repository}: no commit in {response.url}")
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self.database_path.write_text(commit.group(), encoding="utf-8")

    def catalog(self) -> dict[str, Package]:
        """The only package."""
        if not self.database_path.is_file():
            self.refresh()
        commit = self.database_path.read_text(encoding="utf-8")
        package = Package(
            name=self.package,
            version=commit[:_SHORT_COMMIT],
            filename=f"{commit}.tar.gz",
            description=self._description,
            url=self.repository,
            packager=self._owner,
            groups=(self._group,),
        )
        return {package.name: package}

    def package_url(self, package: Package) -> str:
        """The archive of the commit."""
        return self._url(f"archive/{package.filename}")

    def preview_url(self, package: Package) -> str:
        """There are no pictures."""
        return ""

    def offers(self, name: str) -> bool:
        """Whether it is its package."""
        return name == self.package

    def is_newer(self, available: str, installed: str) -> bool:
        """The last commit replaces any other one."""
        return available != installed


def github_stores(report: Callable[[str, int], None] | None = None) -> list[Store]:
    """The repositories that Retrobox offers."""
    return [
        GitHubStore(
            "RetroBat-Official/retrobat-bezels",
            _DECORATIONS_DEF_DIR,
            group="decorations",
            description="RetroBat bezels",
            report=report,
        ),
        GitHubStore(
            "RetroboxProject/retrobox-shaders",
            _SHADERS_DIR,
            group="shaders",
            description="Retrobox shaders",
            report=report,
        ),
    ]
