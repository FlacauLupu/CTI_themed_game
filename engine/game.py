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
        self.gameWindow = pygame.display.set_mode((SCREEN_WIDTH, SCREEN_HEIGHT))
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

        # Developer-defined car layout (edit this list to design puzzles).
        # Each entry: {"lane": <lane_index>, "tile_x": <int>, "speed": <int>, "sprite": <idx>, "direction": <1|-1>}
        initial_car_layout = [
            {"lane": 1, "tile_x": 5, "speed": 1, "sprite": 0, "direction": -1},
            {"lane": 2, "tile_x": 3, "speed": 2, "sprite": 1, "direction": 1},
            {"lane": 3, "tile_x": 8, "speed": 1, "sprite": 0, "direction": -1},
        ]

        self.world = World(self.tiles, [car1, car2], car_layout=initial_car_layout)

        chicken = pygame.image.load("assets/gaina.png")
        self.player = Player(100, 50, chicken)

        self.renderer = Renderer(self.gameWindow)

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
        # Memento stacks for runtime undo (player + world state snapshots)
        self._mementos = []
        self._max_mementos = 200

        # Game-over UI state (set when player collides with a car)
        self.game_over = False
        self._reset_rect = None
        self._btn_retry_rect = None
        self._btn_menu_rect = None
        self._ui_font = pygame.font.SysFont(None, 28)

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
                        # check collision immediately for keyboard moves
                        try:
                            for car in getattr(self.world, "cars", []):
                                if self.player.rect.colliderect(car.rect):
                                    self.handle_collision(car)
                                    break
                        except Exception:
                            pass
                    if ev.key == pygame.K_DOWN:
                        self.player.move(0, 1)
                        try:
                            for car in getattr(self.world, "cars", []):
                                if self.player.rect.colliderect(car.rect):
                                    self.handle_collision(car)
                                    break
                        except Exception:
                            pass
                    if ev.key == pygame.K_LEFT:
                        self.player.move(-1, 0)
                        try:
                            for car in getattr(self.world, "cars", []):
                                if self.player.rect.colliderect(car.rect):
                                    self.handle_collision(car)
                                    break
                        except Exception:
                            pass
                    if ev.key == pygame.K_RIGHT:
                        self.player.move(1, 0)
                        try:
                            for car in getattr(self.world, "cars", []):
                                if self.player.rect.colliderect(car.rect):
                                    self.handle_collision(car)
                                    break
                        except Exception:
                            pass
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

                    if ev.type == pygame.MOUSEBUTTONDOWN:
                        # If game over and restart/menu buttons visible, check for click
                        if self.game_over:
                            try:
                                pos = ev.pos
                                # Retry button clicked
                                if self._btn_retry_rect and self._btn_retry_rect.collidepoint(pos):
                                    try:
                                        self.world.respawn()
                                    except Exception:
                                        log.exception("Error respawning cars on retry click")
                                    try:
                                        self.player.respawn()
                                    except Exception:
                                        log.exception("Error respawning player on retry click")
                                    # clear game-over state and button rects
                                    # clear runtime mementos (reset history)
                                    try:
                                        self._mementos.clear()
                                    except Exception:
                                        self._mementos = []
                                    self.game_over = False
                                    self._reset_rect = None
                                    self._btn_retry_rect = None
                                    self._btn_menu_rect = None
                                # Main Menu clicked: currently a no-op (placeholder)
                                elif self._btn_menu_rect and self._btn_menu_rect.collidepoint(pos):
                                    log.info("Main Menu clicked (not implemented)")
                            except Exception:
                                log.exception("Error handling game-over click")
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
                    # If the game is over, ignore runtime commands
                    if self.game_over:
                        # Skip executing commands while game over
                        pass
                    else:
                        # Duck type: command executes against the game
                        if hasattr(act, "execute"):
                            # Save memento before mutating state so rewind can restore
                            try:
                                self._save_memento()
                            except Exception:
                                log.exception("Failed to save memento")

                            act.execute(self)
                        else:
                            # Fallback for legacy dict actions (if any)
                            a = act.get("action")
                            try:
                                self._save_memento()
                            except Exception:
                                pass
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
            self.world.draw(self.gameWindow)
            self.player.draw(self.gameWindow)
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
            self.ui.draw(self.gameWindow)

            # Draw game-over overlay and reset button before drawing
            # cursors so the cursor appears above the overlay.
            if self.game_over:
                self._draw_reset_button()

            # update renderer cursors and draw them on top of everything
            self.renderer.set_cursors(self.cursors)
            self.renderer.update()

            # Single flip per frame to present the composed frame.
            try:
                pygame.display.flip()
            except Exception:
                pass

        # cleanup
        try:
            self.network.stop()
        except Exception:
            pass
        pygame.quit()

    def handle_collision(self, car):
        # Enter game-over state and show Restart button. The level will
        # be reset only when the player clicks the Restart button.
        log.info("Collision with car: %s. Entering game-over.", getattr(car, 'sprite', '<car>'))
        try:
            self.game_over = True
            # compute restart panel and buttons (centered)
            panel_w = 360
            panel_h = 160
            px = (SCREEN_WIDTH - panel_w) // 2
            py = (SCREEN_HEIGHT - panel_h) // 2
            # panel rect used only to position buttons
            self._reset_rect = pygame.Rect(px, py, panel_w, panel_h)
            btn_w = 140
            btn_h = 54
            # Retry button on left, Main Menu on right
            gap = 20
            rx = px + (panel_w - (btn_w * 2 + gap)) // 2
            ry = py + panel_h - btn_h - 20
            self._btn_retry_rect = pygame.Rect(rx, ry, btn_w, btn_h)
            self._btn_menu_rect = pygame.Rect(rx + btn_w + gap, ry, btn_w, btn_h)
        except Exception:
            log.exception("Error entering game-over state")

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
            # If we're in game-over, attempt to map the pinch to the
            # overlay buttons (Retry / Main Menu). Otherwise, forward to
            # the normal UI panel handler.
            try:
                if self.game_over:
                    # try to get cursor position for this hand
                    pos = None
                    c = self.cursors.get(hand)
                    if isinstance(c, dict) and "pos" in c:
                        pos = c["pos"]
                    elif self.cursors:
                        first = next(iter(self.cursors.values()))
                        if isinstance(first, dict) and "pos" in first:
                            pos = first["pos"]

                    if pos is not None:
                        xn, yn = pos
                        px = int(xn * SCREEN_WIDTH)
                        py = int(yn * SCREEN_HEIGHT)
                        # Retry
                        if self._btn_retry_rect and self._btn_retry_rect.collidepoint((px, py)):
                            try:
                                self.world.respawn()
                            except Exception:
                                log.exception("Error respawning cars on retry pinch")
                            try:
                                self.player.respawn()
                            except Exception:
                                log.exception("Error respawning player on retry pinch")
                            # clear mementos and exit game-over
                            try:
                                self._mementos.clear()
                            except Exception:
                                self._mementos = []
                            self.game_over = False
                            self._reset_rect = None
                            self._btn_retry_rect = None
                            self._btn_menu_rect = None
                            return
                        # Main Menu
                        if self._btn_menu_rect and self._btn_menu_rect.collidepoint((px, py)):
                            log.info("Main Menu pinch clicked (not implemented)")
                            return
                    # no overlay hit: ignore pinch while game-over
                    return

                # normal UI handling when not game-over
                res = self.ui.handle_pinch()
                if res is not None:
                    # handle UI actions
                    if res.get("action") == "cleared":
                        self.interpreter.load([])
                    elif res.get("action") == "run":
                        seq = self.ui.get_sequence()
                        self.interpreter.load(seq)
                    elif res.get("action") == "rewind":
                        try:
                            self.rewind()
                        except Exception:
                            log.exception("Error rewinding via UI")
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

    # Memento operations for runtime rewind
    def _save_memento(self):
        # Snapshot player tile coords + dir and all car tile_x positions
        try:
            player_state = {
                "tile_x": getattr(self.player, "tile_x", None),
                "tile_y": getattr(self.player, "tile_y", None),
                "dir": getattr(self.player, "dir", None),
            }
            cars_state = [getattr(c, "tile_x", None) for c in getattr(self.world, "cars", [])]
            m = {"player": player_state, "cars": cars_state}
            self._mementos.append(m)
            if len(self._mementos) > self._max_mementos:
                self._mementos.pop(0)
        except Exception:
            log.exception("Failed to save memento")

    def rewind(self):
        # Restore last memento (undo one step). Returns True if restored.
        if self.game_over:
            return False
        if not self._mementos:
            return False
        try:
            m = self._mementos.pop()
            p = m.get("player", {})
            if p:
                try:
                    self.player.tile_x = p.get("tile_x", self.player.tile_x)
                    self.player.tile_y = p.get("tile_y", self.player.tile_y)
                    self.player.dir = p.get("dir", self.player.dir)
                    self.player.rect.topleft = (self.player.tile_x * TILE_SIZE, self.player.tile_y * TILE_SIZE)
                except Exception:
                    log.exception("Failed to restore player from memento")
            cars = getattr(self.world, "cars", [])
            cs = m.get("cars", [])
            for i, c in enumerate(cars):
                try:
                    c.tile_x = cs[i] if i < len(cs) else c.tile_x
                    c.rect.topleft = (c.tile_x * TILE_SIZE, c.tile_y * TILE_SIZE)
                except Exception:
                    continue
            return True
        except Exception:
            log.exception("Failed to rewind memento")
            return False

    def _draw_reset_button(self):
        # Draw a centered reset button when crashed
        if not self._reset_rect:
            return
        try:
            # dim background overlay
            s = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT), pygame.SRCALPHA)
            s.fill((0, 0, 0, 100))
            self.gameWindow.blit(s, (0, 0))
            # draw panel background
            pygame.draw.rect(self.gameWindow, (40, 40, 40), self._reset_rect, border_radius=8)
            title = self._ui_font.render("Game Over", True, (230, 230, 230))
            tx = self._reset_rect.x + (self._reset_rect.w - title.get_width()) // 2
            ty = self._reset_rect.y + 18
            self.gameWindow.blit(title, (tx, ty))

            # draw buttons
            if self._btn_retry_rect:
                pygame.draw.rect(self.gameWindow, (60, 180, 80), self._btn_retry_rect, border_radius=8)
                txt = self._ui_font.render("Retry", True, (255, 255, 255))
                tx = self._btn_retry_rect.x + (self._btn_retry_rect.w - txt.get_width()) // 2
                ty = self._btn_retry_rect.y + (self._btn_retry_rect.h - txt.get_height()) // 2
                self.gameWindow.blit(txt, (tx, ty))

            if self._btn_menu_rect:
                pygame.draw.rect(self.gameWindow, (100, 120, 200), self._btn_menu_rect, border_radius=8)
                txt = self._ui_font.render("Main Menu", True, (255, 255, 255))
                tx = self._btn_menu_rect.x + (self._btn_menu_rect.w - txt.get_width()) // 2
                ty = self._btn_menu_rect.y + (self._btn_menu_rect.h - txt.get_height()) // 2
                self.gameWindow.blit(txt, (tx, ty))
        except Exception:
            log.exception("Failed to draw reset button")
