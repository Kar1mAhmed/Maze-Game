import pygame

global Num_of_kids, Number_of_rows, Number_of_cols, Level_time

Number_of_rows = 20
Number_of_cols = 20
Num_of_kids = 3
Level_time = 'default'


def get_settings():
    return Number_of_rows, Number_of_cols, Num_of_kids , Level_time



pygame.display.init()
_info = pygame.display.Info()
# Leave a margin so the window fits on screen with the taskbar / title bar.
SCREEN_WIDTH = min(_info.current_w, 1600) - 80
SCREEN_HEIGHT = min(_info.current_h, 1000) - 120

