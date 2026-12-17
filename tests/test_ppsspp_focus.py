"""PPSSPP pauses itself when its window loses the focus."""

from retrobox.configgen.generators.ppsspp.ppssppGenerator import PPSSPPGenerator


def test_the_game_pauses_itself_when_unfocused():
    """The option is set by the generator, so Home does not pause the game another way."""
    assert PPSSPPGenerator().pauses_when_unfocused(None) is True
