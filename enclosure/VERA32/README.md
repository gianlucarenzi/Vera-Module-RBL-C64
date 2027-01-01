# VERA32 nel guscio inferiore del Commodore 64

Il guscio inferiore del C64 (due metà) è rifatto per ospitare la scheda **VERA32** con la scheda **VERA-HDMI-Expansion** sopra, e
il coperchio superiore (la metà destra, dal lato joystick, ha l'apertura del pannello laterale chiusa a filo; la sinistra è l'originale). Aperture sul retro: due finestre USB da pannello, due DB9 per joystick da pannello sul fianco destro, la finestra HDMI
e l'asola dell'interruttore dell'adattatore (nel coperchio superiore, dietro il bordo del guscio inferiore); distanziali e viti come in `C64-layout.json`.

## Filmato di presentazione

[![Filmato di presentazione](Vera-Module-RBL-C64-VERA32.png)](https://github.com/gianlucarenzi/Vera-Module-RBL-C64/blob/master/enclosure/VERA32/Vera-Module-RBL-C64-VERA32.mp4)

* **MP4** (1920x1080, 35 s): [Vera-Module-RBL-C64-VERA32.mp4](https://github.com/gianlucarenzi/Vera-Module-RBL-C64/blob/master/enclosure/VERA32/Vera-Module-RBL-C64-VERA32.mp4) — download diretto: [raw](https://github.com/gianlucarenzi/Vera-Module-RBL-C64/raw/master/enclosure/VERA32/Vera-Module-RBL-C64-VERA32.mp4)
* GIF (640 px, 10 fotogrammi al secondo, più leggera dell'originale del workflow): [Vera-Module-RBL-C64-VERA32.gif](https://github.com/gianlucarenzi/Vera-Module-RBL-C64/blob/master/enclosure/VERA32/Vera-Module-RBL-C64-VERA32.gif)

Si vedono il guscio inferiore, la scheda VERA32 che arriva dall'alto, i quattro distanziali per la scheda HDMI e le viti
di H5 e H6, la scheda HDMI, le quattro viti M3x6, il coperchio superiore con la tastiera originale, poi un giro di
360° della camera a 45° dall'alto. Lo fa il workflow **VERA32 video** (*Actions > VERA32 video > Run workflow*;
`tools/vera32_video.py`, `tools/vera32_timeline.py`, `tools/make_vera32_video.sh`): i fotogrammi sono resi con
Blender Cycles in job paralleli, poi ffmpeg fa MP4 e GIF. Il risultato si scarica anche dall'artefatto `vera32-video`
del run; `VERA32-board.wrl.gz` e `vera32-board.json` sono la scheda VERA32 per la scena.

## File

| file | cosa è |
| --- | --- |
| `C64-bottom-left-VERA32.stl` / `.step`, `C64-bottom-right-VERA32.stl` / `.step` | le due metà del guscio inferiore |
| `C64-top-right-VERA32.stl` / `.step` | la metà destra del coperchio superiore (a filo sul lato joystick) |
| `C64-layout.json` | posizioni di scheda, porte, distanziali e viti; si rifà con `tools/computer_bottom/make_bottom.py` del progetto VERA32 |
| `Vera-Module-RBL-C64-VERA32.mp4`, `.gif`, `.png` | il filmato di presentazione (35 s, 1920x1080), la versione GIF e il fotogramma finale usato come copertina |
| `VERA32-board.wrl.gz`, `vera32-board.json` | la scheda VERA32 (VRML) e i contorni delle due schede, per il filmato |

Gli STEP sono fatti da FreeCAD dalle mesh degli STL (ogni triangolo una faccia, un solo solido chiuso; `tools/computer_bottom/stl_to_step.py`
del progetto VERA32): copie a facce triangolari per le misure e le quote, non modelli da modificare.

