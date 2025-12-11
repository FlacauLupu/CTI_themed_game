"""Player entity and movement helpers.

Defines the `Player` class which stores position, sprite and facing
direction. Movement is measured in whole tiles (multiples of
`TILE_SIZE`) and helper methods `move_forward`, `rotate_left`, and
`rotate_right` implement the player-facing movement semantics used by
the in-game interpreter.
"""

import pygame
from .config import TILE_SIZE

# Player class representing the user-controlled character
class Player:
    def __init__(self, x, y, sprite):
        # Accept x,y as pixel coordinates for backwards compatibility
        # but store position internally as tile indices so movement is
        # always aligned to the tile grid.
        self.sprite = sprite
        self.tile_x = int(x) // TILE_SIZE
        self.tile_y = int(y) // TILE_SIZE
        # direction: 0=up,1=right,2=down,3=left
        self.dir = 2
        # rect follows pixel coordinates derived from tiles
        self.rect = pygame.Rect(self.tile_x * TILE_SIZE, self.tile_y * TILE_SIZE, TILE_SIZE, TILE_SIZE)
        # remember spawn tile for respawn on collision
        self._spawn_tile_x = self.tile_x
        self._spawn_tile_y = self.tile_y

    def move(self, dx, dy):
        # Move the player by integer tile offsets; the caller typically
        # supplies -1/0/1 values to shift in grid steps.
        self.tile_x += int(dx)
        self.tile_y += int(dy)
        self.rect.topleft = (self.tile_x * TILE_SIZE, self.tile_y * TILE_SIZE)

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
        # Ensure rect stays aligned with tile position
        self.rect.topleft = (self.tile_x * TILE_SIZE, self.tile_y * TILE_SIZE)

    def draw(self, win):
        win.blit(self.sprite, (self.tile_x * TILE_SIZE, self.tile_y * TILE_SIZE))

    def respawn(self):
        # Reset player to spawn tile
        self.tile_x = getattr(self, "_spawn_tile_x", self.tile_x)
        self.tile_y = getattr(self, "_spawn_tile_y", self.tile_y)
        self.rect.topleft = (self.tile_x * TILE_SIZE, self.tile_y * TILE_SIZE)
