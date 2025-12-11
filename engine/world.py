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
    def __init__(self, tiles, car_sprites, car_layout=None):
        # `tiles` is a mapping of tile names to Tile instances used for
        # drawing the background. `car_sprites` is a list of images used
        # to instantiate `Car` objects.
        self.tiles = tiles
        self.car_sprites = car_sprites
        self.lanes = self._generate_lanes()
        # `car_layout` is an optional list of dicts the developer can
        # provide to place cars explicitly. Each entry should contain:
        # {"lane": <lane_index>, "tile_x": <int>, "speed": <int>, "sprite": <idx>, "direction": <1|-1>}
        self._initial_layout = car_layout
        if car_layout:
            self.cars = self._spawn_from_layout(car_layout)
        else:
            self.cars = self._spawn_cars()

    def _spawn_from_layout(self, layout):
        cars = []
        for entry in layout:
            try:
                lane_idx = int(entry.get("lane", 0))
                lane = self.lanes[lane_idx]
                sprite_idx = int(entry.get("sprite", 0))
                sprite = self.car_sprites[sprite_idx % len(self.car_sprites)]
                speed = int(entry.get("speed", 1))
                direction = int(entry.get("direction", 1))
                tile_x = int(entry.get("tile_x", -1))
                car = Car(lane_y=lane["y"], speed=speed, sprite=sprite, direction=direction)
                car.tile_x = tile_x
                car._spawn_tile_x = tile_x
                car.rect.topleft = (car.tile_x * TILE_SIZE, car.tile_y * TILE_SIZE)
                cars.append(car)
            except Exception:
                continue
        return cars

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

        max_tiles = SCREEN_WIDTH // TILE_SIZE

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
                # randomize starting tile_x so cars are spread along the lane
                if direction >= 0:
                    # moving left->right: start a bit off the left edge
                    spawn_tile = random.randint(-3, max_tiles // 2)
                else:
                    # moving right->left: start off the right half
                    spawn_tile = random.randint(max_tiles // 2, max_tiles + 3)

                car.tile_x = spawn_tile
                car._spawn_tile_x = spawn_tile
                car.rect.topleft = (car.tile_x * TILE_SIZE, car.tile_y * TILE_SIZE)
                cars.append(car)
        return cars

    def respawn(self):
        # Reset all cars to their original spawn X positions.
        for car in self.cars:
            try:
                car.tile_x = getattr(car, "_spawn_tile_x", car.tile_x)
                car.rect.topleft = (car.tile_x * TILE_SIZE, car.tile_y * TILE_SIZE)
            except Exception:
                # keep robust if a car lacks attributes
                pass

    def _prune_offscreen(self, margin_tiles=10):
        # Remove cars that have moved far off-screen (beyond margin_tiles)
        # so they don't reappear during a puzzle. This respects developer
        # placed cars which should not respawn automatically.
        from .config import SCREEN_WIDTH

        max_tiles = SCREEN_WIDTH // TILE_SIZE
        new_cars = []
        for car in self.cars:
            try:
                if car.tile_x is None:
                    new_cars.append(car)
                    continue
                if car.tile_x < -margin_tiles or car.tile_x > (max_tiles + margin_tiles):
                    # drop car
                    continue
                new_cars.append(car)
            except Exception:
                new_cars.append(car)
        self.cars = new_cars

    def update(self):
        # kept for compatibility; does nothing so cars don't move every frame
        pass

    def step(self, player=None):
        # Advance cars once (called when player moves). We use a simple
        # chain of responsibility to move cars and then check for
        # collisions with the provided `player` (if any).
        from .chain import MoveCarsHandler, CollisionHandler

        # Pre-check: player may have moved into a car's current tile
        if player is not None:
            for car in getattr(self, "cars", []):
                try:
                    if player.rect.colliderect(car.rect):
                        return {"collision": True, "car": car}
                except Exception:
                    continue

        move_handler = MoveCarsHandler()
        coll_handler = move_handler.set_next(CollisionHandler())

        context = {"world": self, "player": player}
        # First run move handler which performs per-tile checks and may
        # return a collision immediately.
        res = move_handler.handle(context)
        if res:
            return res

        # Post-check: in case some cars didn't move but overlap now
        post = CollisionHandler().handle(context)

        # Remove cars that moved far off-screen after the step
        try:
            self._prune_offscreen()
        except Exception:
            pass

        return post

    def draw(self, win):
        for lane in self.lanes:
            for x in range(0, 30):
                win.blit(self.tiles["road"].image, (x * TILE_SIZE, lane["y"]))

        for car in self.cars:
            car.draw(win)
