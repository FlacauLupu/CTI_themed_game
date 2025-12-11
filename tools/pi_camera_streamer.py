"""Pi Camera JPEG streamer for Raspberry Pi 4B.

Run this with Python 3.13 (required by `picamera2`). It captures frames from the
Raspberry Pi Camera Module 2 using picamera2 + libcamera, encodes them as JPEG,
and streams them over WebSocket to be consumed by `hand_tracker.py` running on
Python 3.11 (MediaPipe).

Example usage on the Pi:
  python3.13 tools/pi_camera_streamer.py --host 0.0.0.0 --port 9000 --width 640 --height 480 --fps 20

Then start the tracker (Python 3.11) on the Pi or another machine:
  python3.11 tools/hand_tracker.py --input-mode stream --stream-uri ws://<pi-ip>:9000 --uri ws://localhost:8765

Frames are sent as binary JPEG messages; an initial metadata JSON message is
sent once per connection with width/height information.
"""
import argparse
import asyncio
import json
import queue
import signal
import threading
import time

from picamera2 import Picamera2
from picamera2.encoders import JpegEncoder
from picamera2.outputs import Output
from libcamera import Transform
import websockets


class FrameQueueOutput(Output):
    """picamera2 Output that pushes JPEG bytes into a bounded queue."""

    def __init__(self, frame_queue: queue.Queue):
        super().__init__()
        self.frame_queue = frame_queue

    def outputframe(self, frame, keyframe=True, timestamp=None):  # type: ignore[override]
        try:
            if self.frame_queue.full():
                try:
                    self.frame_queue.get_nowait()
                except queue.Empty:
                    pass
            self.frame_queue.put_nowait(bytes(frame))
        except queue.Full:
            pass
        except Exception:
            # Swallow transient errors to keep streaming
            pass


async def frame_handler(websocket, path, frame_queue: queue.Queue, stop_event: threading.Event, meta: dict):
    try:
        await websocket.send(json.dumps(meta))
        while not stop_event.is_set():
            try:
                frame = frame_queue.get(timeout=1.0)
            except queue.Empty:
                continue
            try:
                await websocket.send(frame)
            except Exception:
                break
    finally:
        try:
            await websocket.close()
        except Exception:
            pass


async def run_server(host: str, port: int, frame_queue: queue.Queue, stop_event: threading.Event, meta: dict):
    async def _handler(ws, path=None):
        return await frame_handler(ws, path, frame_queue, stop_event, meta)

    async with websockets.serve(_handler, host, port, max_size=5 * 1024 * 1024, ping_interval=20, ping_timeout=20):
        print(f"WebSocket frame server started on ws://{host}:{port}")
        while not stop_event.is_set():
            await asyncio.sleep(0.2)


def start_capture(frame_queue: queue.Queue, stop_event: threading.Event, width: int, height: int, fps: int, hflip: bool, vflip: bool, quality: int):
    fps = max(1, fps)
    picam2 = Picamera2()
    transform = Transform(hflip=hflip, vflip=vflip)
    config = picam2.create_video_configuration(main={"size": (width, height), "format": "RGB888"}, transform=transform, controls={"FrameDurationLimits": (int(1_000_000 / fps), int(1_000_000 / fps))})
    picam2.configure(config)

    encoder = JpegEncoder(q=quality)
    output = FrameQueueOutput(frame_queue)

    picam2.start_recording(encoder, output)
    print(f"Camera started {width}x{height}@{fps}fps, quality={quality}")
    try:
        while not stop_event.is_set():
            time.sleep(0.05)
    finally:
        try:
            picam2.stop_recording()
        except Exception:
            pass
        try:
            picam2.close()
        except Exception:
            pass


def parse_args():
    p = argparse.ArgumentParser()
    p.add_argument("--host", default="0.0.0.0", help="WebSocket host to bind")
    p.add_argument("--port", type=int, default=9000, help="WebSocket port to bind")
    p.add_argument("--width", type=int, default=640, help="Capture width")
    p.add_argument("--height", type=int, default=480, help="Capture height")
    p.add_argument("--fps", type=int, default=20, help="Target FPS")
    p.add_argument("--quality", type=int, default=80, help="JPEG quality (0-100)")
    p.add_argument("--hflip", action="store_true", help="Flip horizontally")
    p.add_argument("--vflip", action="store_true", help="Flip vertically")
    return p.parse_args()


def main():
    args = parse_args()

    stop_event = threading.Event()
    frame_queue: queue.Queue = queue.Queue(maxsize=2)

    def handle_sig(signum, frame):
        stop_event.set()

    signal.signal(signal.SIGINT, handle_sig)
    signal.signal(signal.SIGTERM, handle_sig)

    capture_thread = threading.Thread(target=start_capture, args=(frame_queue, stop_event, args.width, args.height, args.fps, args.hflip, args.vflip, args.quality), daemon=True)
    capture_thread.start()

    meta = {"type": "meta", "format": "jpeg", "width": args.width, "height": args.height, "fps": args.fps}

    try:
        asyncio.run(run_server(args.host, args.port, frame_queue, stop_event, meta))
    finally:
        stop_event.set()
        capture_thread.join(timeout=1)
        print("Streamer stopped")


if __name__ == "__main__":
    main()
