"""Command pattern implementations for player actions.

Each Command implements an `execute(game)` method and encapsulates a
single game action (move, rotate, forward). Commands operate against
the `Game` instance passed to `execute` so they can affect both the
`player` and the `world` (for example advancing cars after a forward
move).
"""

from __future__ import annotations
from dataclasses import dataclass
from typing import Any


class Command:
    """Base command interface."""

    def execute(self, game: Any):
        raise NotImplementedError()


@dataclass
class MoveCommand(Command):
    dx: int
    dy: int

    def execute(self, game: Any):
        # Move the player by dx/dy tiles
        game.player.move(self.dx, self.dy)


class ForwardCommand(Command):
    def execute(self, game: Any):
        # Move forward according to player's facing and then step world
        game.player.move_forward()
        try:
            # world.step accepts player for collision context
            res = game.world.step(game.player)
            # If the world-step reported a collision, propagate to game
            if isinstance(res, dict) and res.get("collision"):
                game.handle_collision(res.get("car"))
        except Exception:
            # keep game robust; collision handling is best-effort
            pass


class RotateLeftCommand(Command):
    def execute(self, game: Any):
        game.player.rotate_left()


class RotateRightCommand(Command):
    def execute(self, game: Any):
        game.player.rotate_right()
