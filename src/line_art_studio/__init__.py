"""Line Art Studio for OrcaSlicer 2.5.

A tab that turns a photo into one unbroken line, and a slicing step that draws the line on its base.
"""
import json
import os
import re
import threading
import time
from dataclasses import replace as dc_replace

import orca

from . import plate, slicing_step
from .core import art as art_module
from .core import autotone, filament_colors, legibility, linework
from .core import job_marks, modes, pipeline, placeholder, plates, project_drawings
from .core import sampler, shapes, splice
from .core import stipple, style_tiles
from .core.image import GrayImage
from .ui import PAGE_HTML

STATUS_FILE = "last_run.json"
BASE_WAIT_S = 60  # a base loads in a few seconds; longer than this and it is not coming
BASE_NAME = placeholder.BASE_NAME
SAMPLER_NAME = "line_art_studio_sampler"
DRAFT_NAMES = tuple(draft.name for draft in sampler.standard_drafts(art_module.Params()))
PLATE_NAMES = (BASE_NAME, SAMPLER_NAME, *DRAFT_NAMES)  # how our objects are told from the user's
BLANK_BASE = "The base would print blank."
DRAWING_GONE = ("A project file does not hold the drawing, and this base's is no longer saved on this computer. Delete the "
                "base, open your photo in the Line Art Studio tab, press Add to plate and slice again.")
TWO_DRAWINGS = ("This plate holds bases of two different drawings. Move one of them to a plate of its own, or delete it, "
                "and slice again.")
WHICH_DRAWING = ("This base has had more than one drawing, and the project does not name the one it prints. Open your photo in "
                 "the Line Art Studio tab, press Update drawing and slice again.")
CANNOT_UPDATE = ("OrcaSlicer did not let the plugin change this project's settings, so the drawing on the plate was kept. For "
                 "another drawing, delete the base in Prepare and press Add to plate.")
UNPLANNED_ERROR = "Line Art Studio ran into a fault of its own ({kind}: {error}). Press the button again, or restart OrcaSlicer."
NO_PICTURE = "Pick a photo first."
FULL_PLATE = ("The sampler fills two plates of its own. Start a new project in OrcaSlicer (File > New Project), then press "
              "the button again.")

LABELS_OFF = ("This project has a Line Art Studio base, but with Label objects off nothing tells whether this plate prints it. "
              "Turn on Label objects in Process > Others and slice again.")
COPY_ON_ANOTHER_PLATE = ("A copy of this base stands on another plate and would get this drawing too. Delete that copy and try "
                         "again. To keep it, delete the base on this plate instead: the button then adds a new one.")


def prints_any(gcode, names):
    """Whether the print holds an object of one of these names, in whichever way the slicer names its objects."""
    return any(name in line for line in splice.object_lines(gcode.splitlines()) for name in names)


def why_the_base_is_blank(gcode, job, outcome):
    drafts_of_another_job = job is not None and not pipeline.is_sampler(job) and not prints_any(gcode, [BASE_NAME])
    return DRAWING_GONE if job is None or drafts_of_another_job else outcome.message


def job_files(mark, project_settings):
    """The saved drawings this base may print: the one its project names, else every one there is."""
    drawing = project_drawings.drawings_in(project_settings, slicing_step.STEP).get(mark)
    if drawing is not None:
        return [job_marks.job_file(mark, drawing)]
    if mark == job_marks.UNMARKED:  # 1.x kept one drawing for all of its projects
        return [job_marks.job_file(mark)]
    return job_marks.job_files_of(mark, os.listdir(orca.host.plugin.storage()))


def job_of_the_print(gcode, project_settings):
    """The saved job of our base in this print; None when it has none, or when the print is not ours."""
    marks = job_marks.marks_in(splice.object_lines(gcode.splitlines()), PLATE_NAMES)
    if len(marks) > 1:
        raise art_module.ArtError(TWO_DRAWINGS)
    files = job_files(marks.pop(), project_settings) if marks else []
    if len(files) > 1:
        raise art_module.ArtError(WHICH_DRAWING)
    return read_json(files[0]) if files else None


def remove_if_possible(path):
    try:
        os.remove(path)
    except OSError:
        pass


def storage_path(name):
    return os.path.join(orca.host.plugin.storage(), name)


def read_json(name):
    try:
        with open(storage_path(name), encoding="utf-8") as handle:
            return json.load(handle)
    except FileNotFoundError:
        return None


def write_json(name, data):
    with open(storage_path(name), "w", encoding="utf-8") as handle:
        json.dump(data, handle)


def write_file(path, content):
    with open(path, "wb") as handle:
        handle.write(content)


def preset_value(key):
    try:
        return orca.host.preset_bundle().full_config_value(key)
    except (RuntimeError, KeyError):
        return None


def current_layer_height():
    try:
        return float(preset_value("layer_height"))
    except (TypeError, ValueError):
        return 0.2


def stack_heights(params, layer_height):
    """Thickness of the base, the art and the whole print, given the slicer's first layer."""
    try:
        first = float(preset_value("initial_layer_print_height"))
    except (TypeError, ValueError):
        first = layer_height
    base = first + (params.base_layers - 1) * layer_height
    art = params.art_layers * layer_height
    return {"base": base, "art": art, "total": base + art}


def is_switched_on(setting):
    """A preset that does not say counts as on, so nobody gets a warning about nothing."""
    return str(preset_value(setting)) not in ("0", "false")


def prime_tower_on():
    return is_switched_on(slicing_step.TOWER_SETTING)


def labels_on():
    return is_switched_on(slicing_step.LABELS_SETTING)


def printer_state():
    return {
        "nozzle": art_module.machine_from_config(preset_value).nozzle,
        "layer_height": current_layer_height(),
        "tower": prime_tower_on(),
        "labels": labels_on(),
        "bambu": prints_from_slicing(),
    }


def prints_from_slicing():
    """Only Bambu printers run the G-code step right after slicing; the others run it at export, after the preview."""
    return "Bambu" in str(preset_value("printer_model") or "Bambu")


def slicing_step_selected():
    return slicing_step.STEP in slicing_step.chosen_steps(preset_value(slicing_step.SETTING))


def this_wheel():
    """The name OrcaSlicer knows this version by: it keeps every wheel's storage in a folder of that name."""
    return os.path.basename(os.path.normpath(orca.host.plugin.storage()))


def presets_unsaved():
    """OrcaSlicer 2.5.2 opens the base as a project, which stops on unsaved preset changes."""
    try:
        return bool(orca.host.plater().is_presets_dirty())
    except (RuntimeError, AttributeError):
        return False


def before_save_state():
    """What the note above the save button needs; a saved job means the permission questions were answered."""
    return {"unsaved": presets_unsaved(), "first_save": not any_job_saved()}


def any_job_saved():
    return any(map(job_marks.is_job_file, os.listdir(orca.host.plugin.storage())))


def filament_slots():
    """The project's filaments, in slot order; slot numbers start at 1."""
    try:
        names = list(orca.host.preset_bundle().current_filament_preset_names())
    except (RuntimeError, AttributeError):
        names = []
    colors = re.findall(r"#[0-9A-Fa-f]{6}", str(preset_value("filament_colour") or ""))
    count = max(len(names), len(colors), 1)
    return [
        {
            "slot": index + 1,
            "name": names[index] if index < len(names) else f"Filament {index + 1}",
            "color": colors[index] if index < len(colors) else "#808080",
        }
        for index in range(count)
    ]


def running_version():
    return str(orca.host.app_info()["version"])


def plate_objects():
    """The models in the open project; empty when OrcaSlicer cannot list them."""
    try:
        return list(orca.host.model().objects())
    except RuntimeError:
        return []


def plate_count():
    """How many plates the project has: OrcaSlicer keeps the prime tower's place on each of them."""
    return len(str(preset_value("wipe_tower_x") or "").split(","))


def selected_plate_objects():
    """The models on the plate that is open in OrcaSlicer."""
    objects = plate_objects()
    if not objects:
        return []
    selected, count = orca.host.model().current_plate_index(), plate_count()
    bed = art_module.machine_from_config(preset_value).bed
    return [obj for obj in objects
            if any(plates.is_on_plate(copy.offset(), bed, selected, count) for copy in obj.instances())]


def is_named(obj, names):
    return any(name in (label or "") for label in (obj.input_file, obj.name) for name in names)


def in_project(*names):
    """Whether the project holds an object of ours by one of these names, on any plate."""
    return any(is_named(obj, names) for obj in plate_objects())


def base_on_selected_plate():
    return any(is_named(obj, (BASE_NAME,)) for obj in selected_plate_objects())


def marks_of(objects, names):
    return job_marks.marks_in([obj.name or obj.input_file or "" for obj in objects], names)


def marks_in_project(names):
    return marks_of(plate_objects(), names)


def stands_on_another_plate(mark):
    """Whether a base with this mark also stands away from the selected plate: OrcaSlicer copies the mark."""
    selected, count = orca.host.model().current_plate_index(), plate_count()
    bed = art_module.machine_from_config(preset_value).bed
    places = [copy.offset() for obj in plate_objects() if mark in marks_of([obj], (BASE_NAME,)) for copy in obj.instances()]
    return not all(plates.is_on_plate(place, bed, selected, count) for place in places)


def job_on_selected_plate():
    """The mark of the base on the selected plate and its saved job, which is None when there is not exactly one base.
    All drawings of a base record the same base, so any of them tells what fits it."""
    marks = marks_of(selected_plate_objects(), (BASE_NAME,))
    if len(marks) != 1:
        return job_marks.UNMARKED, None
    mark = marks.pop()
    files = job_files(mark, preset_value(project_drawings.SETTING))
    return mark, read_json(files[0]) if files else None


def base_with_other_models():
    """Whether the selected plate holds models of the user's next to our base."""
    return base_on_selected_plate() and not all(is_named(obj, PLATE_NAMES) for obj in selected_plate_objects())


def forget_last_run(status_path):
    """From here on a result in the status file belongs to the drawing that was just saved.

    Takes the path, since OrcaSlicer only tells the storage folder inside a plugin callback, not on a worker."""
    remove_if_possible(status_path)


def host_state():
    """What the tab shows about OrcaSlicer: read each time, never remembered, and only on the UI thread."""
    return {
        "filaments": filament_slots(),
        "printer": printer_state(),
        "selected": slicing_step_selected(),
        "can_switch": slicing_step.can_write(),
        "on_plate": base_on_selected_plate(),
        "with_other_models": base_with_other_models(),
        "before_save": before_save_state(),
        "status": read_json(STATUS_FILE),
    }


def base_record(params, height):
    """The plate base these settings need. A saved job keeps it, to tell whether the base on the plate still fits."""
    width, depth = shapes.extents(params.outline)
    return {
        "shape": params.shape,
        "extents": [round(width, 3), round(depth, 3)],
        "height": height,
        "filaments": [params.base_filament, params.art_filament],
    }


def reading_of(params, image):
    """How well the photo will read as a line, measured on the tones the line is drawn from."""
    if image is None:
        return None
    toned = autotone.prepare(image) if params.auto_tone else image
    return legibility.read(toned, *shapes.extents(params.outline), params.spacing * params.line_width)


def image_from_message(raw):
    return GrayImage.from_base64(raw["width"], raw["height"], raw["data"]) if raw else None


class LineArtPage(orca.pages.PagesPluginCapabilityBase):
    # The last line and its key: finding one takes seconds, so saving reuses the previewed line.
    _line_key = None
    _line = None
    _line_lock = threading.Lock()  # one line at a time: a save right after a preview waits for that line
    _generation = 0  # a newer preview request cancels older drawings
    _worker = None
    _switch_wanted = False  # the step goes on once our base is on the plate: earlier, OrcaSlicer asks about unsaved changes
    _tower_wanted = False  # a line in its own filament needs the prime tower, switched on together with the step
    _settings_before = {}  # the settings the plugin changed, with their text before
    _steps_of_others = []  # steps another plugin switched on after ours; they come back together with it
    _base_due = None  # when to stop waiting for a base; only set while something on the plate misses its step for it
    _renewed_entry = None  # the last old entry of ours in OrcaSlicer's list of wheels that was renewed
    _only_our_change = False  # the open preset has no unsaved change but our own
    _awaited_mark = None  # the base being added; other bases of ours may be there already
    _drawings_to_note = {}  # drawing id of each base mark the project's settings must name again after an add
    _noted_over = ""  # the plugin settings that were put back before that add

    def get_name(self):
        return "Line Art Studio"

    def get_ui(self):
        return PAGE_HTML

    def get_icon(self):
        """OrcaSlicer strips the extension, adds .svg and uses an existing path as it is."""
        return os.path.join(os.path.dirname(os.path.abspath(__file__)), "icon.svg").replace("\\", "/")

    def on_message(self, data):
        handlers = {
            "init": self._init,
            "preview": self._preview,
            "save": self._save,
            "sampler": self._sampler,
            "status": self._status,
            "state": self._state,
            "tiles": self._tiles,
            "switch_on": self._switch_on,
            "tower_on": self._tower_on,
        }
        handler = handlers.get(data.get("cmd"))
        if handler is None:
            return
        try:
            handler(data)
        except Exception as error:  # noqa: BLE001  (see _report)
            self._report(error)

    def _report(self, error):
        """Tells the page why a request ended, so its button never stays busy. An error nobody planned for goes on to
        OrcaSlicer's log as well."""
        planned = isinstance(error, (ValueError, OSError))  # ArtError included
        text = str(error) if planned else UNPLANNED_ERROR.format(kind=type(error).__name__, error=error)
        self.post_message({"type": "error", "message": text})
        if not planned:
            raise error

    def _init(self, _data):
        machine = art_module.machine_from_config(preset_value)
        nozzle = machine.nozzle
        left, front, right, back = machine.bed
        size = float(min(art_module.Params().width, right - left, back - front))
        base_slot, line_slot = filament_colors.best_pair([slot["color"] for slot in filament_slots()])
        defaults = art_module.Params(
            width=size,
            height=size,
            line_width=round(nozzle * style_tiles.LINE_WIDTH_PER_NOZZLE, 2),
            base_filament=base_slot,
            art_filament=line_slot,
        )
        self.post_message({
            "type": "init",
            "params": defaults.to_dict(),
            "limits": {**{name: list(limits) for name, limits in art_module.SLIDER_LIMITS.items()}, "min_side": art_module.MIN_SIZE},
            "shapes": shapes.choices(),
            "machine": {
                "nozzle": nozzle,
                "filament": machine.filament_diameter,
                "layer_height": current_layer_height(),
                "max_flow": machine.max_volumetric,
                "bed": list(machine.bed),
                "pause": bool(machine.pause_gcode),
            },
            "styles": list(style_tiles.MODES),
            **self._host_state(),
        })
        self._status(None)

    def _host_state(self):
        """Our own switch is taken back before a base is added, so it is no reason to ask for a saved preset."""
        state = host_state()
        if self._only_our_change and self._changes_are_ours():
            state["before_save"]["unsaved"] = False
        return state

    def _state(self, _data):
        if (self._switch_wanted and self._base_is_there()) or self._base_is_overdue():
            self._switch_on(None)
        elif in_project(*PLATE_NAMES) and slicing_step_selected():
            self._renew_the_steps_wheel()
        self.post_message({"type": "state", **self._host_state()})

    def _renew_the_steps_wheel(self):
        """OrcaSlicer looks up the wheel again whenever the step is written, so one switch off and on is enough.
        Once for each old entry: where that does not help, the plate must not be made unsliced over and over."""
        old = slicing_step.entry_of_another_wheel(preset_value(slicing_step.WHEELS_SETTING), this_wheel())
        if old is None or old == self._renewed_entry or not slicing_step.can_write():
            return
        self._renewed_entry = old
        steps = str(preset_value(slicing_step.SETTING) or "")

        def work():
            # Back to back: a step that another plugin switches on in between would be lost with the second write.
            taken_out = slicing_step.write(slicing_step.without_step(steps))
            if not (taken_out and slicing_step.write(steps)):
                self.post_message({"type": "switch_failed"})

        self._run(work, "line-art-studio-renew")

    def _base_is_there(self):
        if self._awaited_mark is None:
            return in_project(*PLATE_NAMES)
        return self._awaited_mark in marks_in_project(PLATE_NAMES)

    def _base_is_overdue(self):
        """The load failed or was canceled: the other plugins' steps must not stay off for the models still there."""
        return self._base_due is not None and time.monotonic() >= self._base_due

    def _tower_on(self, _data):
        self._tower_wanted = True
        self._switch_on(None)

    def _switch_on(self, _data):
        """Switches on in the open process preset what the line needs: our step, after the steps already there,
        the prime tower for a line in its own filament, and the object names our base is found by."""
        self._switch_wanted = False
        changes = self._missing_settings()
        self._steps_of_others, self._base_due = [], None
        self._awaited_mark, self._drawings_to_note = None, {}
        if not changes:
            return
        self._remember_before(changes)
        self._run(lambda: self._write_settings(changes), "line-art-studio-step")

    def _remember_before(self, settings):
        """Keeps the text these settings have now, so that our change to them can be taken back."""
        if not self._changes_are_ours():
            self._only_our_change = not presets_unsaved()
            self._settings_before = {}
        for setting in settings:
            self._settings_before.setdefault(setting, str(preset_value(setting) or ""))

    def _missing_settings(self):
        changes = {}
        if not slicing_step_selected():
            steps = slicing_step.chosen_steps(preset_value(slicing_step.SETTING))
            missing = [step for step in self._steps_of_others if step not in steps]
            changes[slicing_step.SETTING] = slicing_step.with_step(slicing_step.setting_text(steps + missing))
        if self._tower_wanted and not prime_tower_on():
            changes[slicing_step.TOWER_SETTING] = slicing_step.ON
        if not labels_on():
            changes[slicing_step.LABELS_SETTING] = slicing_step.ON
        drawings = self._drawings_not_noted()
        if drawings:
            changes[project_drawings.SETTING] = drawings
        return changes

    def _drawings_not_noted(self):
        """The project's plugin settings with the drawings of the bases that arrived; None when nothing is missing.
        What a project already names is only replaced in the text we put back ourselves: another project may be open
        by now."""
        text = str(preset_value(project_drawings.SETTING) or "")
        noted, on_the_plate = project_drawings.drawings_in(text, slicing_step.STEP), marks_in_project(PLATE_NAMES)
        missing = {mark: drawing for mark, drawing in self._drawings_to_note.items()
                   if mark in on_the_plate and noted.get(mark) != drawing
                   and (mark not in noted or text == self._noted_over)}
        if not missing or not slicing_step.can_write():
            return None
        try:
            return project_drawings.with_drawings(text, slicing_step.STEP, this_wheel(), missing)
        except project_drawings.UnreadableSettings:
            return None  # a base with one drawing prints without the note

    def _write_settings(self, changes):
        if not slicing_step.write_all(changes):
            self.post_message({"type": "switch_failed"})

    def _run(self, work, name):
        """Runs `work` off the UI thread, or right here when the user refused threads: slower, but it still works."""
        worker = threading.Thread(target=work, name=name, daemon=True)
        try:
            worker.start()
        except PermissionError:
            work()
        else:
            self._worker = worker

    def _request(self, data):
        """Settings, picture, printer and layer height for a tab message, checked against the project."""
        machine = art_module.machine_from_config(preset_value)
        params = art_module.Params.from_dict(data["params"])
        params.validate(machine)
        slots = len(filament_slots())
        if max(params.base_filament, params.art_filament) > slots:
            raise art_module.ArtError(f"This project has {slots} filament(s). Add more in the filament list first.")
        image = image_from_message(data.get("image"))
        return params, image, machine, params.layer_height or current_layer_height()

    def _known_line(self, params, image):
        return self._line if art_module.route_key(params, image) == self._line_key else None

    def _line_for(self, params, image, machine, stop=stipple.never):
        """The line these settings draw, found once and kept for the next request that asks for the same one."""
        line = self._known_line(params, image)
        if line is not None:
            return line
        with self._line_lock:
            line = self._known_line(params, image)
            if line is None:
                line = modes.generate(params, image, machine, stop)
                self._line_key, self._line = art_module.route_key(params, image), line
        return line

    def _stop_when_stale(self):
        """A check that raises once a newer request made the drawing at hand unwanted."""
        generation = self._generation

        def stop():
            if generation != self._generation:
                raise stipple.Canceled()

        return stop

    def _preview(self, data):
        params, image, machine, layer = self._request(data)
        if image is None:
            raise art_module.ArtError(NO_PICTURE)
        state = self._host_state()
        stack = stack_heights(params, layer)
        self._generation += 1
        stop = self._stop_when_stale()

        def work():
            try:
                art = art_module.build(params, self._line_for(params, image, machine, stop), machine, layer)
                reading = reading_of(params, image)
                stop()
                self.post_message({
                    "type": "preview",
                    "request": data.get("request"),
                    "line": linework.pack(art),
                    "stats": art.stats(),
                    "stack": stack,
                    "reading": reading,
                    **state,
                })
            except stipple.Canceled:
                pass
            except Exception as error:  # noqa: BLE001  (see _report)
                if not self._is_stale(stop):
                    self._report(error)

        self._run(work, "line-art-studio-preview")

    @staticmethod
    def _is_stale(stop):
        try:
            stop()
        except stipple.Canceled:
            return True
        return False

    def _tiles(self, data):
        """Draws the photo small in every style, one message each, until a new preview is asked for."""
        params, image, machine, layer = self._request(data)
        stop = self._stop_when_stale()

        def work():
            for mode in style_tiles.MODES:
                try:
                    art = style_tiles.draw(params, mode, image, machine, layer, stop)
                except stipple.Canceled:
                    return
                except ValueError:  # this style cannot draw the picture; the others still can
                    continue
                self.post_message({"type": "tile", "key": data.get("key"), "mode": mode, "line": linework.pack(art)})
            self.post_message({"type": "tiles_done", "key": data.get("key")})

        self._run(work, "line-art-studio-tiles")

    def _save(self, data):
        """Saves the job the next slice draws, for a new base or for the one on the plate.

        A line that is not previewed yet takes seconds to find, so that runs on a worker thread; everything
        read from OrcaSlicer is read here first."""
        params, image, machine, layer = self._request(data)
        if image is None:
            raise art_module.ArtError(NO_PICTURE)
        stack = stack_heights(params, layer)
        base = base_record(params, stack["total"])
        self._tower_wanted = params.two_filaments
        if base_on_selected_plate():
            self._update_drawing(params, image, machine, base, stack["total"])
        else:
            self._add_base(params, image, machine, base, stack)

    def _add_base(self, params, image, machine, base, stack):
        mark = job_marks.new_mark()
        name, content = self._base_file(job_marks.marked(BASE_NAME, mark), params, stack, machine.bed)
        path, job_path, status_path = storage_path(name), storage_path(job_marks.job_file(mark)), storage_path(STATUS_FILE)
        changes_are_ours = self._expect_base(mark)

        def finish():
            write_file(job_path, self._job_text(params, image, machine, base))
            forget_last_run(status_path)
            write_file(path, content)
            self._add_to_plate({"stl": path, "height": stack["total"]}, changes_are_ours)

        self._now_or_on_a_worker(finish, self._known_line(params, image) is not None, "line-art-studio-save")

    def _update_drawing(self, params, image, machine, base, height):
        """Gives the base on the plate another drawing. The one it had stays saved: "Save As" copies a base with its
        mark, so another project may print it. Naming the new one in this project's settings also makes the plate
        need slicing again."""
        mark, job_there = job_on_selected_plate()
        if (job_there or {}).get("base") != base:
            # The saved job still fits the base on the plate; replacing it would break the next slice.
            self.post_message({"type": "saved", "stl": "", "height": height, "plate": "stale"})
            return
        if not slicing_step.can_write():
            raise art_module.ArtError(CANNOT_UPDATE)
        if stands_on_another_plate(mark):
            raise art_module.ArtError(COPY_ON_ANOTHER_PLATE)
        drawing = job_marks.new_mark()
        settings = project_drawings.with_drawings(
            preset_value(project_drawings.SETTING), slicing_step.STEP, this_wheel(), {mark: drawing})
        job_path, status_path = storage_path(job_marks.job_file(mark, drawing)), storage_path(STATUS_FILE)
        self._awaited_mark = None
        self._switch_wanted = bool(self._missing_settings())
        self._remember_before([project_drawings.SETTING])

        def name_it():
            if slicing_step.write(settings, project_drawings.SETTING):
                self.post_message({"type": "saved", "stl": "", "height": height, "plate": "present"})
            else:
                remove_if_possible(job_path)
                self.post_message({"type": "error", "message": CANNOT_UPDATE})

        def finish():
            write_file(job_path, self._job_text(params, image, machine, base))
            forget_last_run(status_path)
            self._run(name_it, "line-art-studio-drawing")

        self._now_or_on_a_worker(finish, self._known_line(params, image) is not None, "line-art-studio-save")

    def _job_text(self, params, image, machine, base):
        line = self._line_for(params, image, machine)
        return json.dumps({**pipeline.job_to_dict(params, line), "base": base}).encode("utf-8")

    def _expect_base(self, mark):
        """Gets ready to add a base: what the preset must hold is written once the base is there. Returns whether
        our own changes to the preset are to be taken back until then."""
        self._awaited_mark = mark
        self._drawings_to_note = {mark: job_marks.FIRST_DRAWING}
        self._switch_wanted = bool(self._missing_settings()) or slicing_step.can_write()
        changes_are_ours = self._changes_are_ours()
        if changes_are_ours:
            self._remember_steps_of_others()
            self._remember_drawings()
        return changes_are_ours

    def _remember_drawings(self):
        """Taking our change back also drops which drawing each base already there prints."""
        if project_drawings.SETTING not in self._settings_before:
            return
        named = project_drawings.drawings_in(preset_value(project_drawings.SETTING), slicing_step.STEP)
        self._drawings_to_note = {**named, **self._drawings_to_note}
        self._noted_over = self._settings_before[project_drawings.SETTING]

    def _now_or_on_a_worker(self, finish, is_quick, name):
        def work():
            try:
                finish()
            except Exception as error:  # noqa: BLE001  (see _report)
                self._report(error)

        if is_quick:
            finish()
        else:
            self._run(work, name)

    @staticmethod
    def _base_file(name, params, stack, bed):
        """The base as a file OrcaSlicer opens: two colored parts, or one plain solid for a one-filament print."""
        if not params.two_filaments:
            return name + ".stl", placeholder.base_stl(params.outline, stack["total"])
        middle = ((bed[0] + bed[2]) / 2, (bed[1] + bed[3]) / 2)
        content = placeholder.two_filament_3mf(
            name, params.outline, stack["base"], stack["total"], params.base_filament, params.art_filament, middle, running_version()
        )
        return name + ".3mf", content

    def _changes_are_ours(self):
        return bool(self._settings_before) and slicing_step_selected()

    def _remember_steps_of_others(self):
        """Taking our change back also drops what another plugin switched on after it; without its step, that
        plugin's plate would print blank."""
        if slicing_step.SETTING not in self._settings_before:
            return
        now = preset_value(slicing_step.SETTING)
        self._steps_of_others = slicing_step.added_since(self._settings_before[slicing_step.SETTING], now)
        if self._steps_of_others and prime_tower_on():
            self._tower_wanted = True

    def _add_to_plate(self, saved, changes_are_ours):
        """Adds the saved file. Our own change to the preset is taken back first and made again afterwards:
        with it in place OrcaSlicer would stop at its unsaved changes question."""
        if self._steps_of_others or (changes_are_ours and in_project(*PLATE_NAMES)):
            self._base_due = time.monotonic() + BASE_WAIT_S

        def work():
            if changes_are_ours:
                self._switch_wanted = slicing_step.write_all(self._settings_before)
            added = plate.add_to_plate(saved["stl"])
            if not added and self._base_due is not None:
                self._base_due = time.monotonic()  # nothing is on its way: the next look at the plate puts them back
            self.post_message({"type": "saved", "plate": "added" if added else "manual", **saved})

        if changes_are_ours:
            self._run(work, "line-art-studio-add")
        else:
            work()

    def _sampler(self, data):
        """Saves the sampler job and opens its two plates of numbered drafts. Finding thirteen lines takes a while,
        so that runs on a worker thread; everything read from OrcaSlicer or the storage folder is read here first."""
        params, image, machine, layer = self._request(data)
        if image is None:
            raise art_module.ArtError(NO_PICTURE)
        if not params.two_filaments:
            raise art_module.ArtError("The sampler needs separate base and line filaments.")
        left, front, right, back = machine.bed
        if min(right - left, back - front) < sampler.BED_SIDE:
            raise art_module.ArtError(f"The sampler needs a {sampler.BED_SIDE:.0f} x {sampler.BED_SIDE:.0f} mm bed.")
        if plate_objects():
            raise art_module.ArtError(FULL_PLATE)
        mark = job_marks.new_mark()
        drafts = sampler.standard_drafts(dc_replace(params, layer_height=layer), mark)
        stack = stack_heights(drafts[0].params, layer)
        project = placeholder.sampler_3mf(sampler.objects(drafts), stack["base"], stack["total"], right - left)
        project_path = storage_path(job_marks.marked(SAMPLER_NAME, mark) + ".3mf")
        job_path, status_path = storage_path(job_marks.job_file(mark)), storage_path(STATUS_FILE)
        self._tower_wanted = params.two_filaments
        changes_are_ours = self._expect_base(mark)

        def finish():
            job = pipeline.sampler_job_to_dict(sampler.job_entries(drafts, sampler.lines(drafts, image, machine)))
            write_file(project_path, project)
            write_file(job_path, json.dumps(job).encode("utf-8"))
            forget_last_run(status_path)
            self._add_to_plate({"stl": project_path, "height": stack["total"], "sampler": True, "drafts": len(drafts),
                                "plates": sampler.PLATE_COUNT}, changes_are_ours)

        self._now_or_on_a_worker(finish, False, "line-art-studio-sampler")

    def _status(self, _data):
        self.post_message({"type": "status", "status": read_json(STATUS_FILE)})


class LineArtSlicing(orca.slicing.SlicingPipelineCapabilityBase):
    def get_name(self):
        return slicing_step.STEP

    def execute(self, ctx):
        if ctx.step != orca.slicing.Step.psGCodePostProcess:
            return orca.ExecutionResult.success("")
        try:
            with open(ctx.gcode_path, encoding="utf-8", newline="") as handle:
                text = handle.read()
            job = job_of_the_print(text, ctx.config_value(project_drawings.SETTING))
            outcome = pipeline.process(text, job, ctx.config_value)
            drawn = outcome.changed or splice.is_done(text)
            if not drawn and not splice.object_lines(text.splitlines()) and in_project(*PLATE_NAMES):
                raise art_module.ArtError(LABELS_OFF)
            if not drawn and prints_any(text, PLATE_NAMES):
                raise art_module.ArtError(f"{BLANK_BASE} {why_the_base_is_blank(text, job, outcome)}")
            if outcome.changed:
                with open(ctx.gcode_path, "w", encoding="utf-8", newline="") as handle:
                    handle.write(outcome.text)
        except (art_module.ArtError, ValueError, OSError) as error:
            write_json(STATUS_FILE, {"ok": False, "changed": False, "message": str(error)})
            # OrcaSlicer only writes a recoverable error to its log; the print would come out as a blank base.
            return orca.ExecutionResult.failure(orca.PluginResult.FatalError, f"Line Art Studio: {error}")
        write_json(STATUS_FILE, {"ok": True, "changed": drawn, "message": outcome.message})
        return orca.ExecutionResult.success(outcome.message)


@orca.plugin
class LineArtStudioPlugin(orca.base):
    def register_capabilities(self):
        orca.request_permissions(threading=True)  # drawing, and switching the slicing step on, run off the UI thread
        orca.register_capability(LineArtPage)
        orca.register_capability(LineArtSlicing)
