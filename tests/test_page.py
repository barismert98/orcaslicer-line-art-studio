"""Rules of the tab's page that hold whatever it looks like."""
import json
import re

import pytest
from orca import harness
from pathlib import Path

ENTRY = Path(__file__).resolve().parent.parent / "src" / "line_art_studio"
NAMED_BY_WRAPPING_LABEL = re.compile(r"<label[^>]*>(?:(?!</label>).)*?<(?:input|select)[^>]*?id=\"(\w+)\"", re.S)


@pytest.fixture(scope="module")
def loaded():
    harness.reset()
    return harness.load(ENTRY)


@pytest.fixture(scope="module")
def page(loaded):
    return loaded.capability("Line Art Studio").get_ui()


def script_of(page):
    return "\n".join(re.findall(r"<script>(.*?)</script>", page, re.S))


def markup_of(page):
    return re.sub(r"<(script|style)>.*?</\1>", "", page, flags=re.S)


def test_every_control_the_script_reads_exists(page):
    ids = set(re.findall(r'\bid="([\w-]+)"', page))
    assert set(json.loads(re.search(r"var fields = (\[.*?\]);", page, re.S).group(1))) <= ids
    assert set(re.findall(r'\$\("([\w-]+)"\)', script_of(page))) <= ids


def test_no_id_is_used_twice(page):
    ids = re.findall(r'\bid="([\w-]+)"', markup_of(page))
    assert len(ids) == len(set(ids))


def test_every_style_has_a_name_and_says_when_to_pick_it(loaded, page):
    styles = re.search(r"var STYLES = \{(.*?)\n  \};", page, re.S).group(1)
    for mode in loaded.module.modes.GENERATORS:
        assert re.search(rf"\b{mode}: ", styles)


def test_every_shape_has_an_icon(loaded, page):
    icons = re.search(r'id="shapes"(.*?)</section>|id="shapes"(.*?)</div>', page, re.S).group(0)
    for shape in loaded.module.shapes.SHAPES:
        assert f'"{shape}"' in icons


def test_contrast_darkness_and_size_have_a_slider_and_a_number(page):
    for field in ("contrast", "gamma", "diameter"):
        for control in (field, f"{field}Slider"):
            assert re.search(rf'<input id="{control}"', page), control


def test_every_input_has_an_accessible_name(page):
    named = set(NAMED_BY_WRAPPING_LABEL.findall(markup_of(page))) | set(re.findall(r'<label[^>]* for="(\w+)"', page))
    for tag in re.findall(r"<(?:input|select)\b[^>]*>", markup_of(page)):
        field = re.search(r'\bid="(\w+)"', tag)
        assert "aria-label" in tag or "hidden" in tag or (field and field.group(1) in named), tag


def test_the_page_loads_nothing_from_outside(page):
    assert not re.search(r"""(?:src|href)=["']https?:|@import|url\(["']?https?:""", page)


def test_the_page_follows_the_app_theme(page):
    assert "--orca-bg" in page and "--orca-fg" in page


def test_a_shared_plate_asks_for_arrange_before_slicing(page):
    script = script_of(page)
    assert re.search(r'var CLEAR_BASE_FIRST = "[^"]*press Arrange', script)
    assert "if (host.with_other_models) slice = CLEAR_BASE_FIRST" in script
