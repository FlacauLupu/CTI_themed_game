"""Car entity for the game world.

This module defines the `Car` class which represents a vehicle traveling
along a lane. Cars can be advanced per-frame (`update`) or in stepped
mode (`step`) when the game advances cars only after the player moves.
"""

import pygame
from .config import TILE_SIZE, SCREEN_WIDTH


class Car:
    def __init__(self, lane_y, speed, sprite, direction=1):
        # direction: 1 => left-to-right (increasing x)
        #           -1 => right-to-left (decreasing x)
        self.direction = int(direction)
        # lane_y may be provided as pixel Y; convert to tile Y
        self.tile_y = int(lane_y) // TILE_SIZE
        # speed is interpreted as tiles-per-player-move (int)
        self.speed = int(speed)
        self.sprite = sprite

        # Determine initial off-screen tile_x depending on screen width
        from .config import SCREEN_WIDTH

        max_tiles = SCREEN_WIDTH // TILE_SIZE
        if self.direction >= 0:
            self.tile_x = -1
        else:
            self.tile_x = max_tiles + 1

        # remember spawn tile_x for respawn
        self._spawn_tile_x = self.tile_x
        # rect initialized from tile coords
        self.rect = pygame.Rect(self.tile_x * TILE_SIZE, self.tile_y * TILE_SIZE, TILE_SIZE, TILE_SIZE)

    def update(self):
        # Legacy per-frame update: advance by `speed` pixels. The project
        # uses `step()` to move cars in tile increments when the world is
        # advanced (so cars move only after the player moves).
        # keep rect aligned to tile coords (no smooth per-frame movement)
        self.rect.topleft = (self.tile_x * TILE_SIZE, self.tile_y * TILE_SIZE)

    def step(self):
        # Move by `speed` tiles (used by `World.step`). Multiplying by
        # `TILE_SIZE` converts tile units to pixels.
        # Move in tile units. Do NOT wrap automatically during normal
        # gameplay; cars should be placed by the developer and may move
        # off-screen without respawning. Wrapping/respawn only occurs
        # when the level is explicitly reset via `World.respawn()`.
        delta_tiles = int(self.speed) * (1 if self.direction >= 0 else -1)
        self.tile_x += delta_tiles
        self.rect.topleft = (self.tile_x * TILE_SIZE, self.tile_y * TILE_SIZE)

    def draw(self, win):
        win.blit(self.sprite, (self.tile_x * TILE_SIZE, self.tile_y * TILE_SIZE))
