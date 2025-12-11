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
        # Move each car by one step (tile-based)
        for car in getattr(world, "cars", []):
            car.step()
        # Continue chain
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
