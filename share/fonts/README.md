# Fonts of Retrobox's screens

Reachable at `/usr/share/retrobox/fonts` (`/usr/local/share/retrobox/fonts` with `install.sh`).

| File | What it is | License |
| --- | --- | --- |
| `Nunito-{Light,Regular,Medium,Bold}.ttf` | The interface font: static instances of Nunito | `Nunito-OFL.txt` |
| `RetroboxCondensed-Regular.ttf` | Its condensed companion: Nunito Sans at 75 % width, with rounded corners | `NunitoSans-OFL.txt` |
| `NunitoSans-{Regular,Bold}.ttf` | The previous interface font, for the components that still ask for it | `NunitoSans-OFL.txt` |

`RetroboxCondensed-Regular.ttf` is a modified version of Nunito Sans, made with `dev/round_font.py` from the
variable font of [Google Fonts](https://github.com/google/fonts/tree/main/ofl/nunitosans):

```bash
python3 dev/round_font.py "NunitoSans[YTLC,opsz,wdth,wght].ttf" share/fonts/RetroboxCondensed-Regular.ttf \
    --axis wdth=75 --axis wght=400 --axis opsz=12 --axis YTLC=500 --family "Retrobox Condensed"
```

It needs `fonttools` and `skia-pathops`.
