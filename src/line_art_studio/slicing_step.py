"""Switches on what the line needs in the process preset, so nobody has to find the settings."""
import orca

STEP = "Line Art Studio G-code"
SETTING = "slicing_pipeline_plugin"
TOWER_SETTING = "enable_prime_tower"  # there the nozzle is cleaned of the base color before the line starts
LABELS_SETTING = "gcode_label_objects"  # names each object in the G-code; our base is found by its name
WHEELS_SETTING = "plugins"  # OrcaSlicer's own list of where each chosen step comes from: "wheel;cloud id;step"
ON = "1"


def chosen_steps(text) -> list:
    """The steps in the setting's stored text: quoted names, separated by semicolons."""
    steps, current, quoted, escaped = [], "", False, False
    for character in str(text or ""):
        if escaped:
            current, escaped = current + character, False
        elif quoted and character == "\\":
            escaped = True
        elif character == '"':
            quoted = not quoted
        elif character == ";" and not quoted:
            steps.append(current)
            current = ""
        else:
            current += character
    steps.append(current)
    return [step for step in steps if step]


def setting_text(steps) -> str:
    return ";".join('"' + step.replace("\\", "\\\\").replace('"', '\\"') + '"' for step in steps)


def with_step(text) -> str:
    """The setting's text with this step last, after the steps the user already chose."""
    return setting_text([step for step in chosen_steps(text) if step != STEP] + [STEP])


def without_step(text) -> str:
    return setting_text([step for step in chosen_steps(text) if step != STEP])


def added_since(before, now) -> list:
    """The steps in `now` that are neither in `before` nor ours: another plugin switched them on."""
    return [step for step in chosen_steps(now) if step != STEP and step not in chosen_steps(before)]


def entry_of_another_wheel(wheels_text, this_wheel):
    """Our entry in OrcaSlicer's list when it names another version's wheel, as in a project saved before an update.
    OrcaSlicer then calls the plugin missing and does not slice. None when there is nothing to renew; an entry with
    a cloud id is found by that id, whatever the version."""
    for entry in chosen_steps(wheels_text):
        wheel, _, rest = entry.partition(";")
        if rest == ";" + STEP and wheel != this_wheel:
            return entry
    return None


def _process_editor():
    """OrcaSlicer 2.5.0 has no preset editing; there the user switches the step on by hand.

    Looked up by name so the plugin still loads where the editor is missing.
    """
    return getattr(getattr(orca.host, "preset", None), "process", None)


def can_write() -> bool:
    return _process_editor() is not None


def write(text: str, setting: str = SETTING) -> bool:
    """Puts `text` in `setting`. Call it from a worker thread: on the UI thread OrcaSlicer waits for itself.

    Only the open preset changes, as if typed by hand; nothing is saved to disk.
    """
    editor = _process_editor()
    if editor is None:
        return False
    try:
        editor.update(setting, text)
    except (RuntimeError, ValueError, PermissionError, AttributeError):
        return False
    return True


def write_all(changes: dict) -> bool:
    """Writes every setting of {setting: text}; False when one could not be written."""
    return all([write(text, setting) for setting, text in changes.items()])
