"""Tile types and container for tile images.

`Tile` wraps a Pygame surface used for drawing the map. `TileType`
contains a small enum-like collection of constants for readability in
map generation and drawing code.
"""

import pygame


class TileType:
    GRASS = 0
    ROAD = 1
    SIDEWALK = 2


class Tile:
    def __init__(self, image):
        self.image = image
