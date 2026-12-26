"""A job saved with 1.0.0 or 1.2.1 slices to the moves that release made. The digests were written by its own code."""
import hashlib
import json
import re
from pathlib import Path

import pytest
from core import pipeline

FIXTURES = Path(__file__).parent / "fixtures"
RELEASES = {name: json.loads((FIXTURES / name).read_text(encoding="utf-8")) for name in ("jobs_1_0_0.json", "jobs_1_2_1.json")}
SAVED = [(release, mode, slice_name) for release, jobs in RELEASES.items() for mode in jobs for slice_name in jobs[mode]["digest"]]


def digest_of_moves(text):
    """Comments are left out: the preview tags are new, and the printer ignores them."""
    return hashlib.sha256("\n".join(line for line in text.split("\n") if not line.startswith(";")).encode()).hexdigest()


@pytest.mark.parametrize("release,mode,slice_name", SAVED)
def test_a_saved_job_makes_the_same_moves(release, mode, slice_name):
    saved = RELEASES[release][mode]
    text = (FIXTURES / slice_name).read_text(encoding="utf-8")
    config = dict(re.findall(r"^; ([a-z_0-9]+) = (.*)$", text, re.MULTILINE))
    assert digest_of_moves(pipeline.process(text, saved["job"], config.get).text) == saved["digest"][slice_name]
