"""World construction and car management.

This module produces a set of lanes and spawns `Car` objects for each
lane. The world supports a `step()` method which advances all cars by
one step; this is used to move cars only when the player moves forward.
"""

import pygame
import random
from .config import TILE_SIZE, LANES, CARS_PER_LANE, CAR_SPEEDS
from .car import Car


class World:
    def __init__(self, tiles, car_sprites):
        # `tiles` is a mapping of tile names to Tile instances used for
        # drawing the background. `car_sprites` is a list of images used
        # to instantiate `Car` objects.
        self.tiles = tiles
        self.car_sprites = car_sprites
        self.lanes = self._generate_lanes()
        self.cars = self._spawn_cars()

    def _generate_lanes(self):
        lanes = []
        for i in range(LANES):
            lanes.append({
                "type": "road",
                "y": (i + 1) * TILE_SIZE * 2
            })
        return lanes

    def _spawn_cars(self):
        cars = []
        for i, lane in enumerate(self.lanes):
            for _ in range(CARS_PER_LANE):
                sprite = random.choice(self.car_sprites)
                car = Car(
                    lane_y=lane["y"],
                    speed=CAR_SPEEDS[i],
                    sprite=sprite
                )
                # randomize starting x so cars spread
                # Randomize starting x so cars are spread across the lane;
                # the hard-coded 720 is the screen width constant used for
                # spawn range — it's acceptable here as a convenience.
                car.x = random.randint(-3 * TILE_SIZE, 720)
                car.rect.topleft = (car.x, car.y)
                cars.append(car)
        return cars

    def update(self):
        # kept for compatibility; does nothing so cars don't move every frame
        pass

    def step(self):
        # advance cars once (called when player moves)
        for car in self.cars:
            car.step()

    def draw(self, win):
        for lane in self.lanes:
            for x in range(0, 30):
                win.blit(self.tiles["road"].image, (x * TILE_SIZE, lane["y"]))

        for car in self.cars:
            car.draw(win)
