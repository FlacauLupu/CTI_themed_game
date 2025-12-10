"""WebSocket test client for the game.

Usage:
  python tools\ws_test_client.py

This script connects to ws://localhost:8765 and sends:
 - a pointer message every 0.1s (moves a cursor across the screen)
 - a test sequence (two moves) shortly after connecting
"""
import asyncio
import json
import math
import websockets

URI = "ws://localhost:8765"


async def main():
    async with websockets.connect(URI) as ws:
        print("Connected to", URI)

        # send a test sequence after connecting
        seq = [
            {"action": "move", "dx": 0, "dy": -1},
            {"action": "wait", "ms": 200},
            {"action": "move", "dx": 0, "dy": -1},
        ]
        await ws.send(json.dumps({"type": "run_sequence", "sequence": seq}))
        print("Sent test sequence")

        # stream pointer events for 10 seconds
        t0 = asyncio.get_event_loop().time()
        hand = 1
        while asyncio.get_event_loop().time() - t0 < 10:
            elapsed = asyncio.get_event_loop().time() - t0
            # make the pointer move in a circle/scan
            x = 0.5 + 0.4 * math.cos(elapsed * 1.5)
            y = 0.5 + 0.3 * math.sin(elapsed * 1.5)
            msg = {"type": "pointer", "hand": hand, "x": x, "y": y, "pinch": False}
            await ws.send(json.dumps(msg))
            await asyncio.sleep(0.1)

        print("Done streaming pointer events")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("Interrupted")
