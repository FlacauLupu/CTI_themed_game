"""Chain of Responsibility handlers for world stepping and collision.

This module provides handlers that can be composed into a chain to
process a world-step: first moving cars, then checking for collisions
with the player. Handlers receive a `context` dictionary and may return
an outcome dictionary (for example indicating a collision).
"""

from typing import Optional, Any


class Handler:
    def __init__(self):
        self._next = None

    def set_next(self, nxt: "Handler") -> "Handler":
        self._next = nxt
        return nxt

    def handle(self, context: dict) -> Optional[dict]:
        # Default: pass to next handler
        if self._next:
            return self._next.handle(context)
        return None


class MoveCarsHandler(Handler):
    def handle(self, context: dict) -> Optional[dict]:
        world = context.get("world")
        player = context.get("player")
        # Move each car by its speed in tile-steps and check for
        # collisions after each intermediate tile move so that fast
        # cars cannot skip over the player.
        for car in getattr(world, "cars", []):
            try:
                steps = abs(int(car.speed))
                direction = 1 if getattr(car, "direction", 1) >= 0 else -1
                for _ in range(steps):
                    # perform one tile step (do NOT wrap automatically)
                    car.tile_x += direction

                    # update rect from tile coords
                    from .config import TILE_SIZE

                    car.rect.topleft = (car.tile_x * TILE_SIZE, car.tile_y * TILE_SIZE)

                    # check collision immediately
                    if player is not None and player.rect.colliderect(car.rect):
                        return {"collision": True, "car": car}
            except Exception:
                # keep loop robust - skip problematic car
                continue

        # Continue chain only if no collision occurred during moves
        return super().handle(context)


class CollisionHandler(Handler):
    def handle(self, context: dict) -> Optional[dict]:
        world = context.get("world")
        player = context.get("player")
        if world is None or player is None:
            return super().handle(context)
        # Check for collision between player rect and any car rect
        for car in getattr(world, "cars", []):
            try:
                if player.rect.colliderect(car.rect):
                    # Report the first collision found
                    return {"collision": True, "car": car}
            except Exception:
                continue
        return super().handle(context)
