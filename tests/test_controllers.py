"""How the controllers of EmulationStation are found again in the launcher."""

from __future__ import annotations

import pytest

from retrobox.configgen.controller import Controller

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
