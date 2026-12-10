"""What the control channel answers to a request to pause for the frontend."""

from __future__ import annotations

import pytest

from retrobox.configgen.hotkeys import HotkeyAction, Keys
from retrobox.launcher import control


def _control(monkeypatch: pytest.MonkeyPatch, **fields: object) -> control.Control:
    monkeypatch.setattr(control, "_create_keyboard", object)
    bindings = {HotkeyAction.PAUSE: Keys(("KEY_P",))}
    channel = control.Control(bindings=bindings, **fields)  # type: ignore[arg-type]
    monkeypatch.setattr(channel, "_toggle_pause", lambda pause: "ok")
    return channel


def test_a_pause_key_needs_the_caller_to_say_the_game_has_the_focus(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Without the focus a key reaches the wrong window: only the pipe does."""
    channel = _control(monkeypatch)
    assert channel.handle("suspend").startswith("error")
    assert channel.handle("suspend focused") == "ok paused"


def test_an_emulator_that_pauses_by_itself_is_left_to_it(monkeypatch: pytest.MonkeyPatch) -> None:
    """Pausing it as well would take its own pause back when it regains the focus."""
    channel = _control(monkeypatch, pauses_unfocused=True)
    assert channel.handle("suspend focused").startswith("error")
    assert channel.handle("suspend").startswith("error")


def test_a_game_with_no_pause_is_left_alone(monkeypatch: pytest.MonkeyPatch) -> None:
    """No pause key and no pipe: nothing to ask for."""
    monkeypatch.setattr(control, "_create_keyboard", object)
    channel = control.Control(bindings={})
    assert channel.handle("suspend focused").startswith("error")
