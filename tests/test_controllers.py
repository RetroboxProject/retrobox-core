"""How the controllers of EmulationStation are found again in the launcher."""

from __future__ import annotations

import pytest

from retrobox.configgen.controller import Controller
from retrobox.configgen.input import Input

# the same controller: SDL 2.26 (the frontend's) makes the CRC from the name that SDL gives it,
# and SDL 2.32 from the one of the kernel
_FRONTEND_GUID = "060041fa6f0e0000a802000000010000"
_OUR_GUID = "0600b7926f0e0000a802000000010000"
_OTHER_GUID = "050057567e0500000920000001800000"


@pytest.fixture(autouse=True)
def _joysticks(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(Controller, "_sdl_joysticks", staticmethod(lambda: [
        ("/dev/input/event5", _OTHER_GUID),
        ("/dev/input/event7", _OUR_GUID),
        ("/dev/input/event9", _OUR_GUID),
    ]))


def test_a_controller_is_found_whatever_the_crc_of_its_name() -> None:
    """And the GUID to go on with is ours; the index tells apart the ones of a model."""
    assert Controller.find_sdl_device(_FRONTEND_GUID, 0) == ("/dev/input/event7", _OUR_GUID)
    assert Controller.find_sdl_device(_FRONTEND_GUID, 1) == ("/dev/input/event9", _OUR_GUID)
    assert Controller.find_sdl_device(_FRONTEND_GUID, 5) == ("/dev/input/event9", _OUR_GUID)
    assert Controller.find_sdl_device("0300" + _FRONTEND_GUID[4:], 0) is None


def test_the_path_that_the_frontend_gives_is_the_one() -> None:
    """It needs no guess."""
    path = "/dev/input/event9"
    assert Controller.find_sdl_device(_FRONTEND_GUID, 0, path) == (path, _OUR_GUID)
    assert Controller.find_sdl_device(_FRONTEND_GUID, 0, "/dev/input/event1") is None


def test_the_mapping_for_the_emulators_has_no_crc() -> None:
    """With it, only an SDL that makes the same one from the name takes the mapping."""
    pad = Controller(
        name="Pad", type="joystick", guid=_OUR_GUID, player_number=1, index=0, real_name="Pad",
        device_path="/dev/input/event7", button_count=11, hat_count=1, axis_count=6,
        inputs_=[("a", Input(name="a", type="button", id="1", value="1", code="305"))],
    )
    line = "060000006f0e0000a802000000010000,Pad,platform:Linux,b:b1,"
    assert pad.generate_sdl_game_db_line() == line
