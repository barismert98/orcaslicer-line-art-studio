"""The setting's text keeps every step the user already chose."""
import sys
import types

import pytest

OURS = '"Line Art Studio G-code"'


@pytest.fixture
def step(monkeypatch):
    monkeypatch.setitem(sys.modules, "orca", types.SimpleNamespace(host=types.SimpleNamespace()))
    monkeypatch.delitem(sys.modules, "slicing_step", raising=False)
    import slicing_step

    yield slicing_step
    sys.modules.pop("slicing_step", None)


@pytest.mark.parametrize("text", ["", None, '""'])
def test_an_empty_setting_gets_only_our_step(step, text):
    assert step.with_step(text) == OURS


def test_other_steps_stay_and_ours_comes_last_once(step):
    text = OURS + ';"Odd; name";"A \\"quoted\\" one"'
    assert step.chosen_steps(text) == ["Line Art Studio G-code", "Odd; name", 'A "quoted" one']
    assert step.with_step(text) == '"Odd; name";"A \\"quoted\\" one";' + OURS
    assert step.without_step(text) == '"Odd; name";"A \\"quoted\\" one"'
    assert step.with_step(step.with_step(text)) == step.with_step(text)


def test_without_a_preset_editor_the_user_is_asked(step):
    assert not step.can_write() and not step.write(OURS)
