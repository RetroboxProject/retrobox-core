"""A fake blue screen that shows what goes on while a Windows game starts.

Run by ``retrobox.launcher.boot_screen``, which writes to its standard input::

    python3 -m retrobox.bsod

The input is what a terminal would show (``\\r`` goes back to the start of the
line, as progress bars do; colors are left out), plus two sequences:

``ESC ] 0 ; text BEL``  the headline
``ESC ] 1 ; text BEL``  how to cancel; without it, the game is starting

It closes at the end of the input, and once another window (the game's) has the
focus. Its exit status is ``CANCELLED`` when the user cancelled.

It is drawn with SDL2, which Retrobox already needs, in the processor: it takes
nothing of the graphics card from the game. The window has the class of the game's windows
(its caller sets it), for the window manager to take them for one program.
"""

from __future__ import annotations

import codecs
import ctypes
import os
import re
import subprocess
import sys
import time
import warnings
from collections import deque
from typing import Final

from retrobox.paths import SHARE_DIR

with warnings.catch_warnings():
    warnings.simplefilter("ignore")  # it tells which SDL2 it uses
    import sdl2
    from sdl2 import sdlttf

CANCELLED: Final = 10

_BLUE: Final = sdl2.SDL_Color(0, 0, 170, 255)
_GREY: Final = sdl2.SDL_Color(170, 170, 170, 255)
_WHITE: Final = sdl2.SDL_Color(255, 255, 255, 255)

_TICK_MS: Final = 50
_BLINK_S: Final = 0.5
_LINES_KEPT: Final = 200

_BEHIND_S: Final = 5.0
"""How long it stays behind the game's window: Wine may close its first one and open
another, and EmulationStation would be seen in between."""

_MOST_S: Final = 180.0
"""How long a game may take to show a window: one that never does is not covered forever."""

_SEQUENCE = re.compile(
    r"\x1b(?:\](\d*);([^\x07\x1b]*)(?:\x07|\x1b\\)|\[[0-?]*[ -/]*[@-~]|[@-Z\\^_])"
)
_UNFINISHED = re.compile(r"\x1b(?:\][^\x07\x1b]*|\[[0-?]*[ -/]*)?\Z")


class Output:
    """The text of the screen, from the bytes of a terminal."""

    def __init__(self) -> None:
        self.lines: deque[str] = deque([""], maxlen=_LINES_KEPT)
        self.title = ""
        self.cancel = ""
        self._decoder = codecs.getincrementaldecoder("utf-8")("replace")
        self._pending = ""
        self._return = False

    def feed(self, data: bytes) -> None:
        """Add what was read."""
        text = self._pending + self._decoder.decode(data)
        unfinished = _UNFINISHED.search(text)
        end = unfinished.start() if unfinished else len(text)
        text, self._pending = text[:end], text[end:]
        start = 0
        for sequence in _SEQUENCE.finditer(text):
            self._write(text[start:sequence.start()])
            if sequence[1] == "0":
                self.title = sequence[2]
            elif sequence[1] == "1":
                self.cancel = sequence[2]
            start = sequence.end()
        self._write(text[start:])

    def _write(self, text: str) -> None:
        for char in text:
            if char == "\n":
                self.lines.append("")
                self._return = False
            elif char == "\r":
                self._return = True
            elif char == "\t" or char.isprintable():
                if self._return:
                    self.lines[-1] = ""
                    self._return = False
                self.lines[-1] += " " if char == "\t" else char

    def rows(self, columns: int, count: int) -> list[str]:
        """The last rows of a terminal of that many columns."""
        rows: list[str] = []
        for line in reversed(self.lines):
            rows[:0] = [line[at:at + columns] for at in range(0, max(len(line), 1), columns)]
            if len(rows) > count:
                break
        while rows and not rows[-1]:
            rows.pop()
        return rows[-count:]


def _font_file() -> str:
    """The system's monospaced font; else, Retrobox's own font."""
    try:
        found = subprocess.run(
            ["fc-match", "-f", "%{file}", "monospace"],
            check=True, capture_output=True, text=True, timeout=5,
        ).stdout
        if os.path.isfile(found):
            return found
    except (OSError, subprocess.SubprocessError):
        pass
    return str(SHARE_DIR / "fonts" / "Nunito-Regular.ttf")


class Screen:
    """The window.

    Raises:
        OSError: It cannot be opened.
    """

    def __init__(self) -> None:
        flags = sdl2.SDL_INIT_VIDEO | sdl2.SDL_INIT_GAMECONTROLLER
        if sdl2.SDL_Init(flags) != 0 or sdlttf.TTF_Init() != 0:
            raise OSError(sdl2.SDL_GetError().decode())
        if sdl2.SDL_GetCurrentVideoDriver() == b"x11":
            # without OpenGL, for which SDL also closes the window and opens another
            sdl2.SDL_SetHint(sdl2.SDL_HINT_FRAMEBUFFER_ACCELERATION, b"0")
        self._window = sdl2.SDL_CreateWindow(
            b"Retrobox", sdl2.SDL_WINDOWPOS_CENTERED, sdl2.SDL_WINDOWPOS_CENTERED,
            1280, 720, sdl2.SDL_WINDOW_FULLSCREEN_DESKTOP,
        )
        if not self._window:
            raise OSError(sdl2.SDL_GetError().decode())
        sdl2.SDL_ShowCursor(sdl2.SDL_DISABLE)
        self._file = _font_file().encode()
        self._font = None
        self._height = 0

    def _use_size(self, height: int) -> None:
        """Load the font for a window of that height."""
        if height == self._height:
            return
        if self._font:
            sdlttf.TTF_CloseFont(self._font)
        self._font = sdlttf.TTF_OpenFont(self._file, max(height // 40, 10))
        if not self._font:
            raise OSError(sdl2.SDL_GetError().decode())
        self._height = height

    def _text(self, text: str, x: int | None, y: int, inverted: bool = False) -> None:
        """Draw a line; centered without an ``x``."""
        colors = (_BLUE, _GREY) if inverted else (_WHITE, _BLUE)
        line = sdlttf.TTF_RenderUTF8_Shaded(self._font, text.encode(), *colors)
        if not line:  # nothing to draw
            return
        target = sdl2.SDL_GetWindowSurface(self._window)
        if x is None:
            x = (target.contents.w - line.contents.w) // 2
        sdl2.SDL_BlitSurface(line, None, target, sdl2.SDL_Rect(x, y, 0, 0))
        sdl2.SDL_FreeSurface(line)

    def draw(self, output: Output, blink: bool) -> None:
        """Draw it all."""
        surface = sdl2.SDL_GetWindowSurface(self._window)
        if not surface:  # the size is changing
            return
        width, height = surface.contents.w, surface.contents.h
        self._use_size(height)
        blue = sdl2.SDL_MapRGB(surface.contents.format, _BLUE.r, _BLUE.g, _BLUE.b)
        sdl2.SDL_FillRect(surface, None, blue)

        step = sdlttf.TTF_FontLineSkip(self._font)
        letter = ctypes.c_int()
        sdlttf.TTF_SizeUTF8(self._font, b"M", letter, None)
        margin = width // 16
        self._text(" Windows ", None, step * 2, inverted=True)
        self._text(output.title, margin, step * 4)

        top, bottom = step * 6, height - step * 3
        rows = output.rows((width - 2 * margin) // max(letter.value, 1), (bottom - top) // step)
        for number, row in enumerate(rows):
            self._text(row, margin, top + number * step)
        self._text(f"{output.cancel} {'_' if blink else ''}".strip(), margin, height - step * 2)
        sdl2.SDL_UpdateWindowSurface(self._window)

    @staticmethod
    def focused() -> bool:
        """Whether the keys go to this window."""
        return bool(sdl2.SDL_GetKeyboardFocus())


def _cancels(event: sdl2.SDL_Event) -> bool:
    """Escape, or Select."""
    if event.type == sdl2.SDL_CONTROLLERDEVICEADDED:
        sdl2.SDL_GameControllerOpen(event.cdevice.which)
    return (
        event.type == sdl2.SDL_KEYDOWN and event.key.keysym.sym == sdl2.SDLK_ESCAPE
        or event.type == sdl2.SDL_CONTROLLERBUTTONDOWN
        and event.cbutton.button == sdl2.SDL_CONTROLLER_BUTTON_BACK
    )


def _read(output: Output) -> bool:
    """Take what there is in the input; False at its end."""
    while True:
        try:
            data = os.read(sys.stdin.fileno(), 65536)
        except BlockingIOError:
            return True
        if not data:
            return False
        output.feed(data)


def run() -> int:
    """Show the screen until the game does."""
    os.set_blocking(sys.stdin.fileno(), False)
    output = Output()
    screen = Screen()
    event = sdl2.SDL_Event()
    starting = focus = time.monotonic()
    had_focus = False
    while _read(output):
        if sdl2.SDL_WaitEventTimeout(event, _TICK_MS):
            while True:
                if event.type == sdl2.SDL_QUIT:
                    return 0
                if _cancels(event) and output.cancel:
                    return CANCELLED
                if not sdl2.SDL_PollEvent(event):
                    break
        now = time.monotonic()
        focused = screen.focused()
        had_focus = had_focus or focused
        if output.cancel:
            starting = focus = now
        elif focused or not had_focus:
            focus = now
        if now - focus >= _BEHIND_S or now - starting >= _MOST_S:
            return 0
        if focused or not had_focus:  # nothing is drawn behind the game
            screen.draw(output, blink=int(now / _BLINK_S) % 2 == 0)
    return 0


if __name__ == "__main__":
    sys.exit(run())
