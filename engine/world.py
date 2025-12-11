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
        from .config import SCREEN_WIDTH

        for i, lane in enumerate(self.lanes):
            # Determine lane direction:
            # - first 2 lanes (i < 2): right->left (direction = -1)
            # - last 2 lanes (i >= LANES - 2): left->right (direction = 1)
            # - middle lanes: alternate direction for variety
            if i < 2:
                direction = -1
            elif i >= len(self.lanes) - 2:
                direction = 1
            else:
                direction = -1 if (i % 2) == 0 else 1

            for _ in range(CARS_PER_LANE):
                sprite = random.choice(self.car_sprites)
                car = Car(
                    lane_y=lane["y"],
                    speed=CAR_SPEEDS[i],
                    sprite=sprite,
                    direction=direction,
                )
                # randomize starting x so cars are spread across the lane
                if direction >= 0:
                    # moving left->right: start a bit off the left edge
                    car.x = random.randint(-3 * TILE_SIZE, int(SCREEN_WIDTH * 0.5))
                else:
                    # moving right->left: start off the right edge so cars
                    # travel into the screen from the right
                    car.x = random.randint(int(SCREEN_WIDTH * 0.5), SCREEN_WIDTH + 3 * TILE_SIZE)

                car._spawn_x = car.x
                car.rect.topleft = (car.x, car.y)
                cars.append(car)
        return cars

    def respawn(self):
        # Reset all cars to their original spawn X positions.
        for car in self.cars:
            try:
                car.x = getattr(car, "_spawn_x", car.x)
                car.rect.topleft = (car.x, car.y)
            except Exception:
                # keep robust if a car lacks attributes
                pass

    def update(self):
        # kept for compatibility; does nothing so cars don't move every frame
        pass

    def step(self, player=None):
        # Advance cars once (called when player moves). We use a simple
        # chain of responsibility to move cars and then check for
        # collisions with the provided `player` (if any).
        from .chain import MoveCarsHandler, CollisionHandler

        move_handler = MoveCarsHandler()
        coll_handler = move_handler.set_next(CollisionHandler())

        context = {"world": self, "player": player}
        return move_handler.handle(context)

    def draw(self, win):
        for lane in self.lanes:
            for x in range(0, 30):
                win.blit(self.tiles["road"].image, (x * TILE_SIZE, lane["y"]))

        for car in self.cars:
            car.draw(win)
