"""Car entity for the game world.

This module defines the `Car` class which represents a vehicle traveling
along a lane. Cars can be advanced per-frame (`update`) or in stepped
mode (`step`) when the game advances cars only after the player moves.
"""

import pygame
from .config import TILE_SIZE, SCREEN_WIDTH


class Car:
    def __init__(self, lane_y, speed, sprite):
        self.x = -TILE_SIZE
        self.y = lane_y
        # speed is interpreted as tiles-per-player-move (int)
        self.speed = speed
        self.sprite = sprite
        self.rect = pygame.Rect(self.x, self.y, TILE_SIZE, TILE_SIZE)

    def update(self):
        # Legacy per-frame update: advance by `speed` pixels. The project
        # uses `step()` to move cars in tile increments when the world is
        # advanced (so cars move only after the player moves).
        self.x += self.speed
        if self.x > SCREEN_WIDTH:
            self.x = -TILE_SIZE
        self.rect.topleft = (self.x, self.y)

    def step(self):
        # Move by `speed` tiles (used by `World.step`). Multiplying by
        # `TILE_SIZE` converts tile units to pixels.
        self.x += int(self.speed * TILE_SIZE)
        if self.x > SCREEN_WIDTH:
            self.x = -TILE_SIZE
        self.rect.topleft = (self.x, self.y)

    def draw(self, win):
        win.blit(self.sprite, (self.x, self.y))
