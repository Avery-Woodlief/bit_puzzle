from __future__ import annotations

import asyncio
import sys
from functools import lru_cache
import html
import pygame
from random import shuffle
import math

def choose(n, k):
    return math.factorial(n)//(math.factorial(k)*math.factorial(n - k))

# Configuration

REDIRECT_URL = "#/projects"

INITIAL_N = 4
WIDTH = 600
HEIGHT = 600

DEFAULT_CELL_SIZE = 80
STATUS_HEIGHT = 50
MAX_GRID_SIZE = min(WIDTH, HEIGHT - STATUS_HEIGHT)
MAX_N = MAX_GRID_SIZE // 5  # Minimum cell size: 5 pixels
EXACT_MAX_N = 6
DIFFICULTIES = {"Easy": 2.0, "Medium": 1.5, "Hard": 1.25, "Expert": 1.0}

FPS = 60

RED = (220, 50, 50)
BLUE = (50, 100, 220)
WHITE = (255, 255, 255)
BORDER = (30, 30, 30)
BACKGROUND = (20, 20, 20)

BUTTON_COLOR = (60, 60, 60)
BUTTON_HOVER = (90, 90, 90)
PANEL_COLOR = (35, 35, 35)


class Square:
    def __init__(self, bit):
        self.bit = bit
        self.flag = bool(self.bit)

    def flip_bit(self, grid: Grid):
        self.bit = int(not bool(self.bit))
        self.flag = bool(self.bit)

        if self.flag:
            grid.count += 1
        else:
            grid.count -= 1

    def __str__(self):
        return f"{self.bit}"


class Grid:
    def __init__(self, N):
        ones = (N ** 2) // 2
        zeros = N ** 2 - ones

        # Ensure that the puzzle is solvable
        if zeros % 2 != 0:
            zeros -= 1
            ones += 1

        self.dim = N

        self.bank = (
            [Square(1) for i in range(ones)] +
            [Square(0) for i in range(zeros)]
        )

        shuffle(self.bank)

        self.body = [
            self.bank[i * N:(i + 1) * N]
            for i in range(N)
        ]

        self.count = ones

    def __str__(self):
        string = ""

        for i in range(self.dim):
            for j in range(self.dim):
                string += f"{self.body[i][j]} "

            string += "\n"

        return string

    def calculate_min_moves(self) -> int:
        red_squares = [
            (row, col)
            for row in range(self.dim)
            for col in range(self.dim)
            if self.body[row][col].bit == 0
        ]

        k = len(red_squares)

        if k == 0:
            return 0

        if k % 2 != 0:
            raise ValueError("The grid is unsolvable.")

        # Precompute Manhattan distances
        distances = [
            [
                abs(a[0] - b[0]) + abs(a[1] - b[1])
                for b in red_squares
            ]
            for a in red_squares
        ]

        @lru_cache(maxsize=None)
        def solve(mask: int) -> int:
            if mask == 0:
                return 0

            # Find the first unmatched square
            i = (mask & -mask).bit_length() - 1

            remaining = mask ^ (1 << i)

            minimum = float("inf")

            # Pair the first square with every other unmatched square
            candidates = remaining

            while candidates:
                j = (candidates & -candidates).bit_length() - 1

                new_mask = remaining ^ (1 << j)

                cost = distances[i][j] + solve(new_mask)

                minimum = min(minimum, cost)

                candidates ^= 1 << j

            return minimum

        result = solve((1 << k) - 1)

        solve.cache_clear()

        return result

    def calculate_approximate_moves(self) -> int:
        # Pair consecutive red squares in serpentine traversal order.
        # Manhattan distances give a guaranteed solvable move budget.
        pending = None
        moves = 0

        for row in range(self.dim):
            columns = range(self.dim) if row % 2 == 0 else range(self.dim - 1, -1, -1)

            for col in columns:
                if self.body[row][col].bit != 0:
                    continue

                if pending is None:
                    pending = (row, col)
                else:
                    moves += abs(row - pending[0]) + abs(col - pending[1])
                    pending = None

        if pending is not None:
            raise ValueError("The grid is unsolvable.")

        return moves

    def calculate_max_moves(self, difficulty):
        if self.dim <= EXACT_MAX_N:
            moves = self.calculate_min_moves()
        else:
            moves = self.calculate_approximate_moves()

        return math.ceil(moves * DIFFICULTIES[difficulty])


# Grid functions

def is_adjacent(cell1, cell2):
    row1, col1 = cell1
    row2, col2 = cell2

    return abs(row1 - row2) + abs(col1 - col2) == 1


def get_cell(position, cell_size, N, offset_x, offset_y):
    x, y = position

    x -= offset_x
    y -= offset_y

    row = y // cell_size
    col = x // cell_size

    if 0 <= row < N and 0 <= col < N:
        return row, col

    return None


def draw_grid(screen, grid, cell_size, selected, offset_x, offset_y):
    for row in range(grid.dim):
        for col in range(grid.dim):

            square = grid.body[row][col]

            rect = pygame.Rect(
                offset_x + col * cell_size,
                offset_y + row * cell_size,
                cell_size,
                cell_size
            )

            color = BLUE if square.flag else RED

            pygame.draw.rect(screen, color, rect)
            pygame.draw.rect(screen, BORDER, rect, 1)

            if (row, col) in selected:
                pygame.draw.rect(
                    screen,
                    WHITE,
                    rect,
                    min(4, max(1, cell_size // 4))
                )


def initialize_game(N):
    grid = Grid(N)

    cell_size = min(DEFAULT_CELL_SIZE, MAX_GRID_SIZE // N)

    grid_width = N * cell_size
    grid_height = N * cell_size

    offset_x = (WIDTH - grid_width) // 2
    offset_y = STATUS_HEIGHT + (HEIGHT - STATUS_HEIGHT - grid_height) // 2

    pygame.display.set_caption(f"Bit Grid - {N} x {N}")

    return grid, cell_size, offset_x, offset_y


# UI functions

def draw_triangle(screen, rect, color=WHITE):
    x, y = rect.center

    pygame.draw.polygon(screen, color, [
        (x - 7, y - 4),  # Top-left
        (x + 7, y - 4),  # Top-right
        (x, y + 5)       # Bottom-center
    ])

def draw_hamburger(screen, rect, color=WHITE):
    x, y = rect.center

    for i in range(-1, 2):
        pygame.draw.line(
            screen,
            color,
            (x - 8, y + i * 5),
            (x + 8, y + i * 5),
            2
        )

def draw_text(screen, font, text, position, color=WHITE):
    message = font.render(text, True, color)
    rect = message.get_rect(center=position)

    screen.blit(message, rect)


def draw_button(screen, font, text, rect, icon=None):
    mouse_position = pygame.mouse.get_pos()

    color = (
        BUTTON_HOVER
        if rect.collidepoint(mouse_position)
        else BUTTON_COLOR
    )

    pygame.draw.rect(screen, color, rect, border_radius=6)
    pygame.draw.rect(screen, WHITE, rect, 1, border_radius=6)

    if icon is None:
        draw_text(screen, font, text, rect.center)

    else:
        icon_rect = pygame.Rect(0, 0, 24, 24)
        icon_rect.midright = (rect.right - 8, rect.centery)

        text_rect = pygame.Rect(
            rect.x,
            rect.y,
            rect.width - 32,
            rect.height
        )

        draw_text(screen, font, text, text_rect.center)

        if callable(icon):
            icon(screen, icon_rect)
        else:
            draw_text(screen, font, icon, icon_rect.center)
def draw_status(screen, font, moves_made, max_moves, elapsed_ms):
    pygame.draw.rect(screen, PANEL_COLOR, (0, 0, WIDTH, STATUS_HEIGHT))
    pygame.draw.line(screen, BORDER, (0, STATUS_HEIGHT - 1), (WIDTH, STATUS_HEIGHT - 1))

    moves = font.render(f"Moves: {moves_made}/{max_moves}", True, WHITE)
    if moves.get_width() > 135:
        moves = pygame.transform.smoothscale(moves, (135, max(1, round(moves.get_height() * 135 / moves.get_width()))))
    screen.blit(moves, moves.get_rect(midleft=(10, STATUS_HEIGHT // 2)))

    minutes, seconds = divmod(elapsed_ms // 1000, 60)
    timer = font.render(f"Time: {minutes:02d}:{seconds:02d}", True, WHITE)
    screen.blit(timer, timer.get_rect(midright=(WIDTH - 15, STATUS_HEIGHT // 2)))


# Difficulty controls

async def select_difficulty(screen, clock):
    font = pygame.font.Font(None, 36)
    small_font = pygame.font.Font(None, 26)
    buttons = {name: pygame.Rect(WIDTH // 2 - 100, 190 + i * 65, 200, 48)
               for i, name in enumerate(DIFFICULTIES)}
    while True:
        for event in pygame.event.get():
            if event.type == pygame.QUIT or (event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE):
                return None
            if event.type == pygame.MOUSEBUTTONUP and event.button == 1:
                for name, rect in buttons.items():
                    if rect.collidepoint(event.pos):
                        return name
        screen.fill(BACKGROUND)
        draw_text(screen, font, "Select difficulty", (WIDTH // 2, 135))
        for name, rect in buttons.items():
            draw_button(screen, small_font, name, rect)
        pygame.display.flip()
        clock.tick(FPS)
        await asyncio.sleep(0)


def difficulty_rects():
    button = pygame.Rect(WIDTH // 2 - 75, 8, 150, 34)
    options = {name: pygame.Rect(button.x, STATUS_HEIGHT + i * 34, button.width, 34)
               for i, name in enumerate(DIFFICULTIES)}
    return button, options


def draw_difficulty(screen, font, difficulty, opened):
    button, options = difficulty_rects()
    draw_button(screen, font, difficulty, button, icon=draw_triangle)
    if opened:
        for name, rect in options.items():
            draw_button(screen, font, name, rect)


def redirect_to_page():
    if sys.platform == "emscripten":
        import platform
        platform.window.parent.location.assign(REDIRECT_URL)


# Play again dialog

async def play_again(screen, clock, won):
    font = pygame.font.Font(None, 36)
    small_font = pygame.font.Font(None, 26)

    panel = pygame.Rect(0, 0, 360, 200)
    panel.center = (WIDTH // 2, HEIGHT // 2)

    yes_button = pygame.Rect(0, 0, 120, 45)
    no_button = pygame.Rect(0, 0, 120, 45)

    yes_button.center = (
        WIDTH // 2 - 75,
        HEIGHT // 2 + 50
    )

    no_button.center = (
        WIDTH // 2 + 75,
        HEIGHT // 2 + 50
    )

    background = screen.copy()

    while True:

        for event in pygame.event.get():

            if event.type == pygame.QUIT:
                return False

            elif event.type == pygame.KEYDOWN:

                if event.key == pygame.K_ESCAPE:
                    return False

                elif event.key == pygame.K_RETURN:
                    return True

            elif event.type == pygame.MOUSEBUTTONUP and event.button == 1:

                if yes_button.collidepoint(event.pos):
                    return True

                elif no_button.collidepoint(event.pos):
                    redirect_to_page()
                    return False

        screen.blit(background, (0, 0))

        pygame.draw.rect(
            screen,
            PANEL_COLOR,
            panel,
            border_radius=10
        )

        pygame.draw.rect(
            screen,
            WHITE,
            panel,
            2,
            border_radius=10
        )

        draw_text(
            screen,
            font,
            "You win!" if won else "Game over!",
            (WIDTH // 2, HEIGHT // 2 - 60)
        )

        draw_text(
            screen,
            small_font,
            "Would you like to play again?",
            (WIDTH // 2, HEIGHT // 2 - 15)
        )

        draw_button(screen, small_font, "Yes", yes_button)
        draw_button(screen, small_font, "No", no_button)

        pygame.display.flip()
        clock.tick(FPS)

        await asyncio.sleep(0)


# Grid dimension input

async def get_new_dimension(screen, clock, current_N, allow_cancel=False):
    font = pygame.font.Font(None, 36)
    small_font = pygame.font.Font(None, 26)

    text = str(current_N)
    error = ""
    replace_text = True

    input_rect = pygame.Rect(0, 0, 200, 50)
    input_rect.center = (WIDTH // 2, HEIGHT // 2 - 20)

    start_button = pygame.Rect(0, 0, 120, 45)
    start_button.center = (WIDTH // 2, HEIGHT // 2 + 60)

    cancel_button = pygame.Rect(WIDTH // 2 + 10, start_button.y, 120, 45)
    if allow_cancel:
        start_button.x = WIDTH // 2 - 130

    while True:

        for event in pygame.event.get():

            if event.type == pygame.QUIT:
                return None

            elif event.type == pygame.KEYDOWN:

                if event.key == pygame.K_ESCAPE:
                    return current_N if allow_cancel else None

                elif event.key == pygame.K_RETURN:

                    if text.isascii() and text.isdigit():

                        new_N = int(text)

                        if 2 <= new_N <= MAX_N:
                            return new_N

                    error = f"Enter a number from 2 to {MAX_N}."

                elif event.key == pygame.K_BACKSPACE:
                    text = text[:-1]
                    replace_text = False
                    error = ""

                elif event.unicode and event.unicode in "0123456789":

                    if replace_text:
                        text = ""
                        replace_text = False

                    if len(text) < 5:
                        text += event.unicode

                    error = ""

            elif event.type == pygame.MOUSEBUTTONUP and event.button == 1:

                if allow_cancel and cancel_button.collidepoint(event.pos):
                    return current_N

                if start_button.collidepoint(event.pos):

                    if text.isascii() and text.isdigit():

                        new_N = int(text)

                        if 2 <= new_N <= MAX_N:
                            return new_N

                    error = f"Enter a number from 2 to {MAX_N}."

        screen.fill(BACKGROUND)

        draw_text(
            screen,
            font,
            "Enter grid dimension N:",
            (WIDTH // 2, HEIGHT // 2 - 100)
        )

        pygame.draw.rect(screen, PANEL_COLOR, input_rect)
        pygame.draw.rect(screen, WHITE, input_rect, 2)

        draw_text(
            screen,
            font,
            text,
            input_rect.center
        )

        draw_button(
            screen,
            small_font,
            "Start",
            start_button
        )

        draw_text(
            screen,
            small_font,
            f"Valid dimensions: 2 - {MAX_N}",
            (WIDTH // 2, HEIGHT // 2 + 115)
        )

        draw_text(
            screen,
            small_font,
            error,
            (WIDTH // 2, HEIGHT // 2 + 150),
            RED
        )

        if allow_cancel:
            draw_button(screen, small_font, "Cancel", cancel_button)

        pygame.display.flip()
        clock.tick(FPS)

        await asyncio.sleep(0)


# Main program

async def main():
    pygame.display.init()
    pygame.font.init()

    screen = pygame.display.set_mode((WIDTH, HEIGHT))
    clock = pygame.time.Clock()

    difficulty = await select_difficulty(screen, clock)
    if difficulty is None:
        pygame.quit()
        return
    dropdown_open = False
    dropdown_button, dropdown_options = difficulty_rects()
    N = INITIAL_N
    dimension_button = pygame.Rect(150, 8, 70, 34)
    font = pygame.font.Font(None, 28)
    dimension_font = pygame.font.Font(None, 24)
    moves_made = 0
    start_time = pygame.time.get_ticks()
    elapsed_ms = 0
    won = False

    grid, cell_size, offset_x, offset_y = initialize_game(N)

    max_moves = grid.calculate_max_moves(difficulty)
    start_time = pygame.time.get_ticks()

    first_cell = None
    second_cell = None

    dragging = False
    running = True
    game_in_progress = True

    while running:

        for event in pygame.event.get():

            # Exit game
            if event.type == pygame.QUIT or (
                event.type == pygame.KEYDOWN and
                event.key == pygame.K_ESCAPE
            ):
                running = False
                break

            # Change grid dimension without changing difficulty.
            elif event.type == pygame.MOUSEBUTTONUP and event.button == 1 and game_in_progress and dimension_button.collidepoint(event.pos) and not dragging:
                dropdown_open = False
                first_cell = second_cell = None
                dragging = False
                paused_at = pygame.time.get_ticks()
                new_N = await get_new_dimension(screen, clock, N, allow_cancel=True)
                if new_N is None:
                    running = False
                    break
                if new_N != N:
                    N = new_N
                    grid, cell_size, offset_x, offset_y = initialize_game(N)
                    max_moves = grid.calculate_max_moves(difficulty)
                    moves_made = 0
                    start_time = pygame.time.get_ticks()
                    elapsed_ms = 0
                    won = False
                    game_in_progress = True
                else:
                    start_time += pygame.time.get_ticks() - paused_at
                break

            # Consume dropdown clicks before they can reach the grid.
            elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1 and game_in_progress and (dropdown_open or dropdown_button.collidepoint(event.pos)):
                first_cell = second_cell = None
                dragging = False
                if dropdown_button.collidepoint(event.pos):
                    dropdown_open = not dropdown_open
                else:
                    chosen = next((name for name, rect in dropdown_options.items() if rect.collidepoint(event.pos)), None)
                    dropdown_open = False
                    if chosen is not None and chosen != difficulty:
                        difficulty = chosen
                        grid, cell_size, offset_x, offset_y = initialize_game(N)
                        max_moves = grid.calculate_max_moves(difficulty)
                        moves_made = 0
                        start_time = pygame.time.get_ticks()
                        elapsed_ms = 0
                        won = False
                        game_in_progress = True

            # Begin selection
            elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1 and game_in_progress:

                first_cell = get_cell(
                    event.pos,
                    cell_size,
                    N,
                    offset_x,
                    offset_y
                )

                second_cell = None
                dragging = first_cell is not None

            # Update selection while dragging
            elif event.type == pygame.MOUSEMOTION and dragging and game_in_progress:

                current_cell = get_cell(
                    event.pos,
                    cell_size,
                    N,
                    offset_x,
                    offset_y
                )

                if current_cell is not None and is_adjacent(first_cell, current_cell):
                    second_cell = current_cell
                else:
                    second_cell = None

            # Flip selected squares
            elif event.type == pygame.MOUSEBUTTONUP and event.button == 1 and game_in_progress:

                if dragging:

                    second_cell = get_cell(
                        event.pos,
                        cell_size,
                        N,
                        offset_x,
                        offset_y
                    )

                    if second_cell is not None and is_adjacent(first_cell, second_cell):

                        row1, col1 = first_cell
                        row2, col2 = second_cell

                        grid.body[row1][col1].flip_bit(grid)
                        grid.body[row2][col2].flip_bit(grid)

                        moves_made += 1

                        won = grid.count == N ** 2

                        if won or moves_made >= max_moves:
                            game_in_progress = False
                            elapsed_ms = pygame.time.get_ticks() - start_time

                first_cell = None
                second_cell = None
                dragging = False

        if not running:
            break

        # Render grid

        selected = {
            cell for cell in (first_cell, second_cell)
            if cell is not None
        }

        screen.fill(BACKGROUND)

        draw_grid(
            screen,
            grid,
            cell_size,
            selected,
            offset_x,
            offset_y
        )

        if game_in_progress:
            elapsed_ms = pygame.time.get_ticks() - start_time

        draw_status(screen, font, moves_made, max_moves, elapsed_ms)
        draw_button(screen, dimension_font, f"N: {N}", dimension_button)
        draw_difficulty(screen, font, difficulty, dropdown_open)

        pygame.display.flip()

        # Restart or exit

        if not game_in_progress:

            if await play_again(screen, clock, won):

                new_N = await get_new_dimension(screen, clock, N)

                if new_N is None:
                    running = False

                else:
                    N = new_N

                    grid, cell_size, offset_x, offset_y = initialize_game(N)




                    first_cell = None
                    second_cell = None

                    dragging = False
                    game_in_progress = True
                    dropdown_open = False
                    moves_made = 0
                    max_moves = grid.calculate_max_moves(difficulty)
                    start_time = pygame.time.get_ticks()
                    elapsed_ms = 0
                    won = False

            else:
                running = False

        clock.tick(FPS)

        await asyncio.sleep(0)

    pygame.quit()


if __name__ == "__main__":
    asyncio.run(main())
