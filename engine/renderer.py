"""Rendering helpers for the main game surface.

`Renderer` wraps the Pygame surface and provides utilities to clear the
screen and draw cursor indicators for hands. Cursors are expressed in
normalized coordinates (0..1) and support a `pinch` flag to change
cursor color when the user is performing actions.
"""

import pygame


class Renderer:
    def __init__(self, win):
        self.win = win
        # cursors: hand_id -> {"pos": (x_norm, y_norm), "pinch": bool}
        self.cursors = {}

    def set_cursors(self, cursors):
        # Accept either: hand_id -> (x_norm, y_norm) OR hand_id -> {"pos":(...), "pinch":bool}
        # Normalize incoming cursor representations into the canonical
        # internal shape so rendering code doesn't have to handle multiple
        # formats.
        normalized = {}
        for hid, val in cursors.items():
            if val is None:
                continue
            if isinstance(val, tuple) or isinstance(val, list):
                normalized[hid] = {"pos": val, "pinch": False}
            elif isinstance(val, dict):
                if "pos" in val:
                    normalized[hid] = {"pos": tuple(val["pos"]), "pinch": bool(val.get("pinch", False))}
                else:
                    # fallback: try to interpret as tuple
                    try:
                        normalized[hid] = {"pos": tuple(val), "pinch": False}
                    except Exception:
                        continue
            else:
                continue
        self.cursors = normalized

    def clear(self):
        # Fill the background; this resets the frame before drawing world
        # and UI elements.
        self.win.fill((50, 200, 50))  # green background

    def update(self):
        # draw cursors on top (white border + colored fill)
        for hand_id, info in self.cursors.items():
            pos = info.get("pos")
            pinch = info.get("pinch", False)
            if not pos:
                continue
            xn, yn = pos
            if xn is None or yn is None:
                continue
            w, h = self.win.get_size()
            x = int(xn * w)
            y = int(yn * h)
            # color: red when pinching, green otherwise
            fill = (200, 30, 30) if pinch else (30, 200, 30)
            outline = (255, 255, 255)
            # Draw an outline and a fill to make the cursor visible on any
            # background. The radius values are small so the cursor doesn't
            # obscure game elements.
            pygame.draw.circle(self.win, outline, (x, y), 8)
            pygame.draw.circle(self.win, fill, (x, y), 6)
        # NOTE: do not flip here. The main loop is responsible for a
        # single `pygame.display.flip()` per frame so overlays (game-over)
        # drawn after cursor rendering are shown consistently.
