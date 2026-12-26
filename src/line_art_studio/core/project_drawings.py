"""Which saved drawing each base of a project prints.

"Save As" copies a project together with the names of its bases, so a base's mark alone cannot tell the copy from the
original. The project's own settings can: OrcaSlicer keeps a text of plugin settings in each project
(print_plugin_config_overrides), a list with one entry per plugin step. Our entry maps the mark of a base to the id of
the drawing it prints. Entries of other plugins are never touched.

OrcaSlicer hands a text setting out with a backslash before each quote and backslash, and takes such a backslash away
from what a plugin writes. Both functions here speak that form: they take the text as read and return it as written.
"""
import json
import re

SETTING = "print_plugin_config_overrides"
STEP_TYPE = "slicing-pipeline"
_DRAWINGS = "drawings"
_LINE_ENDS = {"n": "\n", "r": "\r"}
UNREADABLE = "The plugin settings of this project cannot be read, so the drawing on the plate was kept."


class UnreadableSettings(ValueError):
    """The text is not a list of entries, so nothing may be written over it."""


def drawings_in(text, step) -> dict:
    """The drawing id of each base mark in the project; empty when the project names none."""
    try:
        entry = _entry_of(step, _entries(text))
    except UnreadableSettings:
        return {}
    config = entry.get("cap_config") if entry else None
    drawings = config.get(_DRAWINGS) if isinstance(config, dict) else None
    if not isinstance(drawings, dict):
        return {}
    return {mark: drawing for mark, drawing in drawings.items() if isinstance(drawing, str)}


def with_drawings(text, step, wheel, drawings) -> str:
    """The settings text with `drawings` added to our entry; ids already there for the same marks are replaced."""
    entries = _entries(text)
    entry = _entry_of(step, entries)
    if entry is None:
        entry = {"plugin_key": wheel, "capability": step, "capability_type": STEP_TYPE, "plugin_version": ""}
        entries.append(entry)
    config = entry.get("cap_config")
    entry["cap_config"] = {**(config if isinstance(config, dict) else {}),
                           _DRAWINGS: {**drawings_in(text, step), **drawings}}
    return _with_escapes(json.dumps(entries, separators=(",", ":")))


def _entries(text) -> list:
    if not str(text or "").strip():
        return []
    try:
        entries = json.loads(_without_escapes(text))
    except ValueError as error:
        raise UnreadableSettings(UNREADABLE) from error
    if not isinstance(entries, list):
        raise UnreadableSettings(UNREADABLE)
    return entries


def _without_escapes(text) -> str:
    return re.sub(r"\\(.)", lambda found: _LINE_ENDS.get(found[1], found[1]), text)


def _with_escapes(text) -> str:
    """Backslashes and quotes only: json.dumps leaves no line end in the text."""
    return re.sub(r'(["\\])', r"\\\1", text)


def _entry_of(step, entries):
    """Our entry. It is found by the step's name, since the wheel's name changes with each version."""
    ours = (entry for entry in entries if isinstance(entry, dict)
            and entry.get("capability") == step and entry.get("capability_type") == STEP_TYPE)
    return next(ours, None)
