import asyncio
import json
import logging
from typing import Callable
import queue as _queue

import websockets

log = logging.getLogger("engine.network")


class NetworkServer:
    """Simple WebSocket server to receive pointer events and action sequences.

    Messages are JSON with a `type` field. Supported messages:
      - {"type":"pointer", "hand":1, "x":0.5, "y":0.5, "pinch":false}
      - {"type":"run_sequence", "sequence": [...] }

    The server calls the provided callbacks when messages arrive.
    """

    def __init__(self, host: str = "localhost", port: int = 8765):
        self.host = host
        self.port = port
        self._pointer_cb: Callable[[dict], None] | None = None
        self._pinch_cb: Callable[[dict], None] | None = None
        self._sequence_cb: Callable[[list], None] | None = None
        # thread-safe incoming queue: Game should poll messages from this queue
        # bounded to avoid unbounded memory growth; drop messages when full
        self.incoming: _queue.Queue = _queue.Queue(maxsize=1000)
        self._server = None

        # Note: incoming queue is intentionally bounded to avoid unbounded
        # memory consumption if the client floods messages. The game should
        # poll `get_message()` regularly to keep the queue drained.

    def on_pointer(self, cb: Callable[[dict], None]):
        self._pointer_cb = cb

    def on_sequence(self, cb: Callable[[list], None]):
        self._sequence_cb = cb

    def on_pinch(self, cb: Callable[[dict], None]):
        self._pinch_cb = cb

    async def _handler(self, websocket, path=None):
        # Some versions of websockets pass (websocket, path), others pass only (websocket).
        # Accept an optional `path` to be compatible with both.
        addr = getattr(websocket, "remote_address", None)
        log.info("Client connected: %s", addr)
        try:
            async for msg in websocket:
                # Each incoming message is expected to be a JSON-encoded
                # dictionary with a `type` field. We don't process it here
                # on the network thread — instead we enqueue it for the
                # main game thread to consume to avoid threading issues.
                log.debug("Received raw message: %s", msg)
                try:
                    data = json.loads(msg)
                except Exception:
                    log.exception("Invalid JSON")
                    # reply with error ack (best-effort)
                    try:
                        await websocket.send(json.dumps({"type": "ack", "ok": False, "error": "invalid_json"}))
                    except Exception:
                        log.debug("Failed to send invalid_json ack")
                    continue

                # Enqueue message for the main thread to process; drop if queue is full
                try:
                    self.incoming.put_nowait(data)
                except _queue.Full:
                    # Warn and drop the message: main thread isn't keeping up.
                    log.warning("Incoming queue full — dropping message")
                except Exception:
                    log.exception("Failed to enqueue incoming message")

                # send a lightweight ack back to client (best-effort)
                try:
                    await websocket.send(json.dumps({"type": "ack", "ok": True}))
                except Exception:
                    log.debug("Failed to send ack")
        except (websockets.exceptions.ConnectionClosedOK, websockets.exceptions.ConnectionClosedError) as e:
            # normal client disconnects or protocol errors — log at info level
            log.info("WebSocket connection closed: %s", e)
        except Exception:
            log.exception("WebSocket handler crashed")
        finally:
            log.info("Client disconnected: %s", websocket.remote_address)

    async def _serve(self):
        # increase ping timeouts to be more tolerant of heavy CPU work on clients
        # The `ping_interval`/`ping_timeout` control the keepalive pings
        # exchanged to detect dead connections; these defaults are chosen
        # to tolerate brief stalls but can be tuned if you observe disconnects.
        self._server = await websockets.serve(self._handler, self.host, self.port, ping_interval=30, ping_timeout=30)
        log.info("WebSocket server started on %s:%d", self.host, self.port)
        await self._server.wait_closed()

    def start(self):
        # run the asyncio server in a background thread/event loop
        self._loop = asyncio.new_event_loop()
        self._task = None

        def _run_loop():
            asyncio.set_event_loop(self._loop)
            self._task = self._loop.create_task(self._serve())
            try:
                self._loop.run_forever()
            finally:
                pending = asyncio.all_tasks(loop=self._loop)
                for t in pending:
                    t.cancel()
                self._loop.run_until_complete(self._loop.shutdown_asyncgens())

        import threading

        self._thread = threading.Thread(target=_run_loop, daemon=True)
        self._thread.start()

    def stop(self):
        if hasattr(self, "_loop"):
            self._loop.call_soon_threadsafe(self._loop.stop)
            self._thread.join(timeout=1)

    def get_message(self):
        try:
            return self.incoming.get_nowait()
        except _queue.Empty:
            return None
