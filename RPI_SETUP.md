# Raspberry Pi dual-env camera + tracking setup

Scenariu: Python 3.13 pe Raspberry Pi 4B pentru captura PiCamera2, Python 3.11 pentru tracking MediaPipe și trimitere evenimente către joc.

## 1) Dependențe
- Python 3.11 (tracking): `python3.11 -m pip install -r requirements-tracking.txt`
- Python 3.13 (streamer):
  - Instalează pachetul OS `python3-picamera2` (libcamera) pe Raspberry Pi OS.
  - `python3.13 -m pip install -r requirements-pi-streamer.txt`

## 2) Pornește streamer-ul pe Pi (Python 3.13)
```bash
python3.13 tools/pi_camera_streamer.py --host 0.0.0.0 --port 9000 --width 640 --height 480 --fps 20
```
Parametri utili: `--hflip/--vflip` pentru orientare, `--quality` pentru JPEG. Serverul trimite cadre JPEG binare prin WebSocket și un mesaj meta JSON inițial.

## 3) Pornește tracker-ul (Python 3.11, poate rula pe aceeași placă sau remote)
```bash
python3.11 tools/hand_tracker.py --input-mode stream --stream-uri ws://<pi-ip>:9000 --uri ws://localhost:8765
```
`--uri` este serverul WebSocket al jocului (default 8765). Pentru dezvoltare pe Windows poți folosi camera locală: `--input-mode camera --camera 0`.

## 4) Flux de date
PiCamera2 -> `pi_camera_streamer.py` (JPEG over WS) -> `hand_tracker.py` (MediaPipe, debouncing) -> joc (WS pointer/pinch).

## 5) Notă despre performanță
- Rezoluție mai mică (ex. 640x480) și FPS ~20 sunt prietenoase cu Pi 4B.
- Streamerul trimite cel mai recent cadru; cadrele vechi sunt înlocuite pentru latență minimă.
