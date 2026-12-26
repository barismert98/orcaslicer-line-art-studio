"""Ties each base to its own drawing.

A project file holds the base but not the drawing, and two bases of one size look the same to the slicing step. So
the name of every new base ends in a short random mark, and its job is saved in a file of that mark. OrcaSlicer keeps
an object's name in the project and writes it into the G-code, which brings the mark back at slicing.

A saved drawing is never overwritten, because a copy of the project may still print it. Every later drawing of the same
base gets an id of its own; which one a project prints stands in the project's settings (see project_drawings).
"""
import re
import uuid

MARK_LENGTH = 8
UNMARKED = ""  # a base from a version that saved one job for all of them
_MARK = f"[0-9a-f]{{{MARK_LENGTH}}}"
FIRST_DRAWING = ""  # the drawing a base was added with; its file has no id in the name
_JOB_FILE_RE = re.compile(rf"^job(?:_({_MARK})?(?:_({_MARK}))?)?\.json$")


def new_mark() -> str:
    return uuid.uuid4().hex[:MARK_LENGTH]


def marked(name: str, mark: str) -> str:
    return f"{name}_{mark}" if mark else name


def job_file(mark: str, drawing: str = FIRST_DRAWING) -> str:
    if drawing == FIRST_DRAWING:
        return marked("job", mark) + ".json"
    return f"job_{mark}_{drawing}.json"


def is_job_file(file_name: str) -> bool:
    return _JOB_FILE_RE.match(file_name) is not None


def job_files_of(mark: str, file_names) -> list:
    """The files among `file_names` that hold a drawing of this base."""
    found = ((name, _JOB_FILE_RE.match(name)) for name in file_names)
    return [name for name, match in found if match and (match.group(1) or UNMARKED) == mark]


def marks_in(names, our_names) -> set:
    """The marks on those of `names` that are ours; UNMARKED stands for one of ours without a mark."""
    ours = re.compile(f"(?:{'|'.join(map(re.escape, our_names))})(?:_({_MARK})(?![0-9a-f]))?")
    found = (ours.search(name) for name in names)
    return {match.group(1) or UNMARKED for match in found if match}
