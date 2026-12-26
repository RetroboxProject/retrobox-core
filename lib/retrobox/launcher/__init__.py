"""Building blocks of the emulator launcher (entry point: ``main.py``).

Each module owns one concern of launching a game:

* ``cli``: command-line arguments.
* ``session``: the data shared by every step of one launch.
* ``runner``: the launch sequence itself, from ROM to exit code.
* ``process``: running the emulator command and mapping its exit status.
* ``power``: the power profile a game asks for, while it runs.
* ``hooks``: the ``retrohook`` script runner.
* ``emulator_setup``: which emulators Retrobox can install, and whether a game's is
  missing (EmulationStation asks, and offers the install on its own task screen).
* ``emulator_update``: installing an emulator again, built aside and swapped in only if it
  works; EmulationStation runs it on its task screen when L1 and R1 are held on a game.
* ``controller_monitor``: controller hot-plug watching.
* ``hud``: the MangoHud overlay (HUD text and environment).
* ``hud_bezel``: building the bezel image MangoHud draws as background.
* ``game_state``: ``session.json``, the running game as the outside helpers see it.
* ``emukill``: ``retrobox-emukill``, ending the running game.
"""
