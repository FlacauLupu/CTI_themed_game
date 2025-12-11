import pygame
from pathlib import Path

pygame.init()

SCREEN_WIDTH = 192
SCREEN_HEIGHT = 256
BG = (50, 50, 50)

screen = pygame.display.set_mode((SCREEN_WIDTH, SCREEN_HEIGHT))

current_dir = Path(__file__).parent
path_sprite_sheet = current_dir.parent / "assets" / "rooster.png"

sprite_sheet_image = pygame.image.load(str(path_sprite_sheet)).convert_alpha()


def get_sprite(sheet, width, height, scale):
    image = pygame.Surface((width, height)).convert_alpha()
    image.blit(sheet,(0,0), (0, 0, width, height))
    image = pygame.transform.scale(image, (width*scale, height*scale))
    return image

frame0 = get_sprite(sprite_sheet_image, 24, 24, 10)

run = True
while run:

    screen.fill(BG)


    screen.blit(frame0, (0, 0))

    for event in pygame.event.get():
        if event.type == pygame.QUIT:
            run = False

    pygame.display.update()