"""Entry point for the game.

This simple launcher initializes and runs the `Game` class from
the `engine` package. Running this module starts the Pygame loop.
"""

from engine.game import Game


if __name__ == "__main__":
    Game().run()
