"""Player entity and movement helpers.

Defines the `Player` class which stores position, sprite and facing
direction. Movement is measured in whole tiles (multiples of
`TILE_SIZE`) and helper methods `move_forward`, `rotate_left`, and
`rotate_right` implement the player-facing movement semantics used by
the in-game interpreter.
"""

import pygame
from .config import TILE_SIZE


class Player:
    def __init__(self, x, y, sprite):
        # Store position in pixels; externally movement is requested in
        # tile units and multiplied by `TILE_SIZE`.
        self.x = x
        self.y = y
        self.sprite = sprite
        self.rect = pygame.Rect(x, y, TILE_SIZE, TILE_SIZE)
        # direction: 0=up,1=right,2=down,3=left
        self.dir = 0
        # remember spawn position for respawn on collision
        self._spawn_x = x
        self._spawn_y = y

    def move(self, dx, dy):
        # Move the player by integer tile offsets; the caller typically
        # supplies -1/0/1 values to shift in grid steps.
        self.x += dx * TILE_SIZE
        self.y += dy * TILE_SIZE
        self.rect.topleft = (self.x, self.y)

    def move_forward(self):
        # Translate the current facing direction into a tile move.
        if self.dir == 0:
            self.move(0, -1)
        elif self.dir == 1:
            self.move(1, 0)
        elif self.dir == 2:
            self.move(0, 1)
        elif self.dir == 3:
            self.move(-1, 0)

    def rotate_left(self):
        # Rotate the facing direction counter-clockwise.
        self.dir = (self.dir - 1) % 4

    def rotate_right(self):
        # Rotate the facing direction clockwise.
        self.dir = (self.dir + 1) % 4

    def update(self):
        self.rect.topleft = (self.x, self.y)

    def draw(self, win):
        win.blit(self.sprite, (self.x, self.y))

    def respawn(self):
        # Reset player to spawn position
        self.x = self._spawn_x
        self.y = self._spawn_y
        self.rect.topleft = (self.x, self.y)
