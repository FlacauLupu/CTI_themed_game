"""Main game orchestrator.

This module contains the `Game` class which sets up Pygame, loads assets,
starts the WebSocket `NetworkServer`, polls incoming messages, runs the
`Interpreter`, and coordinates rendering and UI updates.

Network messages (pointer/pinch/run_sequence) are enqueued by the
`NetworkServer` and processed on the main thread to avoid thread-safety
issues with Pygame.
"""

import pygame
from .config import FPS, SCREEN_WIDTH, SCREEN_HEIGHT, TILE_SIZE
from .player import Player
from .world import World
from .renderer import Renderer
from .tiles import Tile
from .network import NetworkServer
from .interpreter import Interpreter
from .ui import UI

import logging

log = logging.getLogger("engine.game")
import logging as _logging
_logging.basicConfig(level=_logging.INFO)

class Game:
    def __init__(self):
        # Initialize Pygame and the main window here. This sets up the
        # rendering surface used by the rest of the engine.
        pygame.init()
        self.win = pygame.display.set_mode((SCREEN_WIDTH, SCREEN_HEIGHT))
        pygame.display.set_caption("CTI - Crossy Road Logic Game")

        self.clock = pygame.time.Clock()

        # Load assets
        self.tiles = {
            "grass": Tile(pygame.image.load("assets/iarba.png")),
            "asfalt": Tile(pygame.image.load("assets/asfalt.png")),
            # alias for road used by World
            "road": Tile(pygame.image.load("assets/asfalt.png")),
            #"sidewalk": Tile(pygame.image.load("assets/sidewalk.png")),
        }

        car1 = pygame.image.load("assets/car_red.png")
        car2 = pygame.image.load("assets/car_blue.png")

        self.world = World(self.tiles, [car1, car2])

        chicken = pygame.image.load("assets/gaina.png")
        self.player = Player(100, 50, chicken)

        self.renderer = Renderer(self.win)

        # UI for blocks (right-hand panel that the user manipulates with pinch)
        self.ui = UI((SCREEN_WIDTH, SCREEN_HEIGHT))

        # Input/network/interpreter setup
        # `cursors` holds normalized pointer positions reported by the
        # hand-tracker; the NetworkServer enqueues messages and the game
        # thread polls them and updates this structure.
        self.cursors = {}  # hand_id -> (x_norm, y_norm)
        self.network = NetworkServer(host="0.0.0.0", port=8765)
        self.network.on_pointer(self._on_pointer)
        self.network.on_pinch(self._on_pinch)
        self.network.on_sequence(self._on_sequence)
        try:
            self.network.start()
        except Exception:
            log.exception("Failed to start network server")

        self.interpreter = Interpreter()
        self.pinch_state = {}  # hand -> bool

    def run(self):
        running = True
        while running:
            self.clock.tick(FPS)
            # Process incoming network messages on the main thread.
            # NetworkServer enqueues JSON messages into an internal queue
            # which we poll here to avoid calling Pygame or UI operations
            # from a background thread (which is not safe).
            try:
                while True:
                    msg = self.network.get_message()
                    if msg is None:
                        break
                    t = msg.get("type")
                    if t == "pointer":
                        self._on_pointer(msg)
                    elif t == "run_sequence":
                        seq = msg.get("sequence")
                        if isinstance(seq, list):
                            self._on_sequence(seq)
                    elif t == "pinch_event":
                        self._on_pinch(msg)
                    elif t == "ui":
                        # UI events could be enqueued; ignore for now
                        pass
            except Exception:
                log.exception("Error processing incoming messages")
            # Handle Pygame events (keyboard, window close, etc.)
            # Input from the hand tracker is processed above from the
            # network queue rather than as Pygame events.
            for ev in pygame.event.get():
                if ev.type == pygame.QUIT:
                    running = False

                if ev.type == pygame.KEYDOWN:
                    if ev.key == pygame.K_UP:
                        self.player.move(0, -1)
                    if ev.key == pygame.K_DOWN:
                        self.player.move(0, 1)
                    if ev.key == pygame.K_LEFT:
                        self.player.move(-1, 0)
                    if ev.key == pygame.K_RIGHT:
                        self.player.move(1, 0)
                    # UI undo/redo shortcuts while building sequence
                    if ev.key == pygame.K_u:
                        try:
                            if self.ui.undo():
                                log.info("UI: undo performed")
                        except Exception:
                            pass
                    if ev.key == pygame.K_r:
                        try:
                            if self.ui.redo():
                                log.info("UI: redo performed")
                        except Exception:
                            pass

            # Update world and player. `world.update()` is kept for
            # compatibility but the world is advanced by `world.step()`
            # only when the player moves forward (to sync car movement).
            self.world.update()
            self.player.update()

            # Interpreter step: the interpreter now returns Command objects
            # from `engine.commands`. If a Command is returned, execute it
            # passing the `Game` instance so commands can operate on both
            # player and world and trigger collision handling if needed.
            act = self.interpreter.step()
            if act is not None:
                try:
                    # Duck type: command executes against the game
                    if hasattr(act, "execute"):
                        act.execute(self)
                    else:
                        # Fallback for legacy dict actions (if any)
                        a = act.get("action")
                        if a == "forward":
                            self.player.move_forward()
                            try:
                                self.world.step(self.player)
                            except Exception:
                                pass
                        elif a == "rotateLeft":
                            self.player.rotate_left()
                        elif a == "rotateRight":
                            self.player.rotate_right()
                        elif a == "move":
                            dx = int(act.get("dx", 0))
                            dy = int(act.get("dy", 0))
                            self.player.move(dx, dy)
                except Exception:
                    log.exception("Error executing command")

            # Render: clear, draw world, player, UI, cursors, then flip.
            # We draw UI after the world/player so it appears on top.
            self.renderer.clear()
            self.world.draw(self.win)
            self.player.draw(self.win)
            # update UI hover based on primary cursor
            primary_pos = None
            if self.cursors:
                # pick first cursor in dict
                first = next(iter(self.cursors.values()))
                if isinstance(first, dict) and "pos" in first:
                    primary_pos = first["pos"]
                elif isinstance(first, (tuple, list)):
                    primary_pos = tuple(first)
            self.ui.update_hover(primary_pos)
            # draw UI on top
            self.ui.draw(self.win)
            # update renderer cursors and flip
            self.renderer.set_cursors(self.cursors)
            self.renderer.update()

        # cleanup
        try:
            self.network.stop()
        except Exception:
            pass
        pygame.quit()

    def handle_collision(self, car):
        # Handle collision consequence: simple respawn for now.
        log.info("Collision with car: %s. Respawning player and cars.", getattr(car, 'sprite', '<car>'))
        try:
            # Reset cars to their initial positions
            try:
                self.world.respawn()
            except Exception:
                log.exception("Error respawning cars")
            # Reset player to its spawn
            self.player.respawn()
        except Exception:
            log.exception("Error handling collision")

    # network callbacks
    def _on_pointer(self, data):
        # data: {"type":"pointer","hand":1,"x":0.5,"y":0.5,"pinch":false}
        # Accept pointer messages sent from the network. These messages
        # are expected to carry normalized coordinates (0..1). We store
        # them in `self.cursors` keyed by the reported `hand` identifier.
        hand = data.get("hand", 1)
        x = data.get("x")
        y = data.get("y")
        pinch = data.get("pinch", False)
        if x is None or y is None:
            return
        # store normalized positions and pinch state
        try:
            self.cursors[hand] = {"pos": (float(x), float(y)), "pinch": bool(pinch)}
        except Exception:
            # fallback: store simple tuple
            self.cursors[hand] = (float(x), float(y))

    def _on_pinch(self, data):
        # data: {"type":"pinch_event","hand":<id>,"event":"start"|"end"}
        # Handle pinch start/end events. These are debounced on the
        # tracker side and arrive as discrete events; when a pinch
        # start occurs we attempt a UI interaction (e.g. add/run/clear).
        hand = data.get("hand")
        ev = data.get("event")
        if hand is None or ev is None:
            return
        if ev == "start":
            self.pinch_state[hand] = True
            log.info("Pinch started: %s", hand)
            # when pinch starts, attempt UI interaction
            try:
                res = self.ui.handle_pinch()
                if res is not None:
                    # handle UI actions
                    if res.get("action") == "cleared":
                        self.interpreter.load([])
                    elif res.get("action") == "run":
                        seq = self.ui.get_sequence()
                        self.interpreter.load(seq)
                    # added block requires no immediate action
            except Exception:
                log.exception("Error handling UI pinch")
        elif ev == "end":
            self.pinch_state[hand] = False
            log.info("Pinch ended: %s", hand)
        # also update cursor stored pinch state if present
        c = self.cursors.get(hand)
        if isinstance(c, dict) and "pos" in c:
            c["pinch"] = (ev == "start")
            self.cursors[hand] = c
        elif isinstance(c, tuple) or isinstance(c, list):
            # convert to dict
            try:
                self.cursors[hand] = {"pos": tuple(c), "pinch": (ev == "start")}
            except Exception:
                pass

    def _on_sequence(self, seq):
        # seq is a list of actions
        self.interpreter.load(seq)
