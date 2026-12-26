"""What the tab is told about a drawing: the line, the colors, whether the photo reads, a tile per style."""
import base64
from array import array

import pytest
from core import art as A, filament_colors, legibility, linework, modes, style_tiles
from core.image import GrayImage

SIDE = 64


def picture(tone):
    return GrayImage(SIDE, SIDE, bytes(tone(x, y) for y in range(SIDE) for x in range(SIDE)))


HALVES = picture(lambda x, y: 20 if x < SIDE // 2 else 235)
FLAT = picture(lambda x, y: 125 + x % 3)
SPECKLE = picture(lambda x, y: 255 * ((x + y) % 2))


@pytest.mark.parametrize("colors, pair", [
    (["#FFFFFF", "#101010"], (1, 2)),
    (["#101010", "#FFFFFF"], (2, 1)),
    (["#FF0000", "#FFFFFF", "#000000"], (2, 3)),
    (["#FFFFFF"], (1, 1)),
    ([], (1, 1)),
])
def test_the_lightest_filament_is_the_base_and_the_darkest_the_line(colors, pair):
    assert filament_colors.best_pair(colors) == pair


@pytest.mark.parametrize("image, verdict", [(HALVES, "good"), (FLAT, "too_flat"), (SPECKLE, "too_fine")])
def test_the_verdict_names_what_is_wrong_with_the_photo(image, verdict):
    assert legibility.read(image, 60, 60, 0.55)["verdict"] == verdict


@pytest.mark.parametrize("mode", list(modes.GENERATORS))
def test_the_packed_line_is_the_art_line(mode):
    params, machine = A.Params(mode=mode, width=60.0, height=60.0), A.Machine()
    art = A.build(params, modes.generate(params, HALVES, machine), machine, 0.2)
    packed = linework.pack(art)
    points = array("h", base64.b64decode(packed["points"]))
    widths = array("H", base64.b64decode(packed["widths"]))
    assert len(points) == 2 * (len(widths) + 1) == 2 * len(art.points)
    assert packed["width"] == packed["height"] == pytest.approx(60, abs=0.1)
    assert max(map(abs, points)) <= 3000 and set(widths) == {round(params.line_width * 1000)}


@pytest.mark.parametrize("mode", style_tiles.MODES)
def test_every_style_draws_a_tile_in_the_frame_s_proportions(mode):
    params = A.Params(shape="rectangle", width=200.0, height=100.0)
    art = style_tiles.draw(params, mode, HALVES, A.Machine(), 0.2, lambda: None)
    assert (art.params.width, art.params.height) == (140.0, 70.0) and len(art.points) > 100
