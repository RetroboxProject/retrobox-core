"""Settings pages that the components bring to ``retrobox --settings``.

retrobox-core describes retrobox.ini's settings itself (``schema.PAGES``).
A component that has a settings file of its own (the overlay's overlay.ini,
say) describes its page in YAML, next to its manifest, and names it there
(``[settings] pages``; its texts in ``[settings] i18n``, see
``components/README.md``)::

    id: overlay                # the page's id (its texts: page.<id>, page.<id>.help)
    icon: input-gaming         # a freedesktop icon name
    ini: overlay.ini           # its file, in /etc/retrobox and ~/.config/retrobox
    dropins: false             # whether <ini>.d/*.ini are read (default: false)
    groups:
      - id: overlay_menu       # group.<id>, group.<id>.help
        settings:
          - {section: overlay, key: side, kind: choice, default: right, choices: [right, left]}
          - {section: overlay, key: dim, kind: decimal, default: "0.75", limits: [0, 1, 0.05]}
          - {section: overlay, key: animation_ms, kind: integer, default: "150",
             limits: [0, 1000, 10, ms]}

``kind`` is one of schema.Kind's names in lower case; ``limits`` is
``[minimum, maximum, step, unit]`` (the last two optional). A component page
can't edit retrobox.ini (that one is the core's), and a page that does not
read is left out with a warning.
"""

from __future__ import annotations

import logging
import re
from typing import TYPE_CHECKING, Any, Final

import yaml

from .schema import PAGES, Group, Kind, Limits, Page, Setting

if TYPE_CHECKING:
    from pathlib import Path

    from retrobox.components import Component

_logger = logging.getLogger(__name__)

CORE_INI: Final = "retrobox.ini"
_INI_RE: Final = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*\.ini$")
_ID_RE: Final = re.compile(r"^[a-z0-9][a-z0-9_]*$")
# The core's last page, which the components' go before
_LAST_CORE_PAGE: Final = "advanced"


class PageError(ValueError):
    """A page description that can't be used."""


def _text(data: dict[str, Any], key: str, default: str = "") -> str:
    value = data.get(key, default)
    if value is None:
        return default
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


def _limits(raw: Any) -> Limits | None:
    if raw is None:
        return None
    if not isinstance(raw, (list, tuple)) or not 2 <= len(raw) <= 4:
        raise PageError(f"limits must be [minimum, maximum, step, unit], not {raw!r}")
    minimum, maximum = float(raw[0]), float(raw[1])
    step = float(raw[2]) if len(raw) > 2 else 1.0
    unit = str(raw[3]) if len(raw) > 3 else ""
    return Limits(minimum, maximum, step, unit)


def _setting(raw: Any) -> Setting:
    if not isinstance(raw, dict):
        raise PageError(f"a setting must be a mapping, not {raw!r}")
    section, key = _text(raw, "section"), _text(raw, "key")
    if not section or not key:
        raise PageError(f"a setting needs a section and a key: {raw!r}")
    try:
        kind = Kind[_text(raw, "kind").upper()]
    except KeyError as err:
        raise PageError(f"{section}.{key}: unknown kind {raw.get('kind')!r}") from err
    limits = _limits(raw.get("limits"))
    if kind in (Kind.INTEGER, Kind.DECIMAL) and limits is None:
        raise PageError(f"{section}.{key}: a number needs limits")
    choices = tuple(str(choice) for choice in raw.get("choices") or ())
    if kind is Kind.CHOICE and not choices:
        raise PageError(f"{section}.{key}: a choice needs choices")
    return Setting(
        section, key, kind, default=_text(raw, "default"), choices=choices, limits=limits
    )


def _group(raw: Any) -> Group:
    if not isinstance(raw, dict) or not _ID_RE.match(_text(raw, "id")):
        raise PageError(f"a group needs an id (a-z, 0-9, _): {raw!r}")
    return Group(_text(raw, "id"), tuple(_setting(item) for item in raw.get("settings") or ()))


def load_page(path: Path, component: str) -> Page:
    """The page described in ``path`` (a component's YAML)."""
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as err:
        raise PageError(f"cannot read it: {err}") from err
    if not isinstance(data, dict):
        raise PageError("it is not a mapping")
    page_id, ini = _text(data, "id"), _text(data, "ini")
    if not _ID_RE.match(page_id):
        raise PageError(f"bad page id {page_id!r}")
    if not _INI_RE.match(ini) or ini == CORE_INI:
        raise PageError(f"bad ini {ini!r}: a file of its own, not {CORE_INI}")
    groups = tuple(_group(item) for item in data.get("groups") or ())
    if not groups:
        raise PageError("it has no groups")
    return Page(
        page_id,
        _text(data, "icon", "preferences-other"),
        groups,
        ini=ini,
        dropins=bool(data.get("dropins", False)),
        component=component,
    )


def component_pages(components: list[Component] | None = None) -> tuple[Page, ...]:
    """The pages of the installed components, by component name."""
    if components is None:
        # pylint: disable-next=import-outside-toplevel  # only the window needs them
        from retrobox.components import installed

        components = [installed()[name] for name in sorted(installed())]
    taken = {page.id for page in PAGES}
    pages: list[Page] = []
    for component in components:
        for path in component.settings_pages:
            try:
                page = load_page(path, component.name)
            except PageError as err:
                _logger.warning("%s: settings page %s left out: %s", component.name, path, err)
                continue
            if page.id in taken:
                _logger.warning(
                    "%s: settings page %r left out: the id is taken", component.name, page.id
                )
                continue
            taken.add(page.id)
            pages.append(page)
    return tuple(pages)


def all_pages(components: list[Component] | None = None) -> tuple[Page, ...]:
    """The core's pages with the components' before the last one (*Advanced*)."""
    extra = component_pages(components)
    core = list(PAGES)
    at = next((i for i, page in enumerate(core) if page.id == _LAST_CORE_PAGE), len(core))
    return (*core[:at], *extra, *core[at:])
