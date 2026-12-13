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

REDIRECT_URL = "/#/projects"

INITIAL_N = 4
WIDTH = 850
HEIGHT = 600

DEFAULT_CELL_SIZE = 80
STATUS_HEIGHT = 50
PREVIEW_WIDTH = 250
GRID_AREA_WIDTH = WIDTH - PREVIEW_WIDTH
MAX_GRID_SIZE = min(GRID_AREA_WIDTH - 20, HEIGHT - STATUS_HEIGHT - 20)
MAX_N = 16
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
STATE_COLORS = [RED, BLUE]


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

    def calculate_path_budget(self):
        # A constructive solution along a serpentine Hamiltonian path.
        # A singleton can be flipped using a triple and its complementary pair.
        if self.dim == 2:
            return self.calculate_min_moves()
        bits = [self.body[r][c].bit for r in range(self.dim)
                for c in (range(self.dim) if r % 2 == 0 else range(self.dim - 1, -1, -1))]
        # Cover zero runs with legal intervals.
        # Here a run of length 1 costs two moves; longer runs can be split.
        moves = 0
        i = 0
        while i < len(bits):
            if bits[i]:
                i += 1
                continue
            j = i
            while j < len(bits) and not bits[j]:
                j += 1
            length = j - i
            if length == 1:
                moves += 2
            else:
                moves += math.ceil(length / self.dim)
            i = j
        # The old two-cell solution remains legal and is another upper bound.
        pair_budget = self.calculate_min_moves() if self.dim <= EXACT_MAX_N else self.calculate_approximate_moves()
        return min(moves, pair_budget)

    def calculate_max_moves(self, difficulty):
        return math.ceil(self.calculate_path_budget() * DIFFICULTIES[difficulty])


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

            color = STATE_COLORS[square.bit]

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

    offset_x = (GRID_AREA_WIDTH - grid_width) // 2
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
    button = pygame.Rect(235, 8, 150, 34)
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
    panel.center = (GRID_AREA_WIDTH // 2, HEIGHT // 2)

    yes_button = pygame.Rect(0, 0, 120, 45)
    no_button = pygame.Rect(0, 0, 120, 45)

    yes_button.center = (
    GRID_AREA_WIDTH // 2 - 75,
    HEIGHT // 2 + 50
)

    no_button.center = (
        GRID_AREA_WIDTH // 2 + 75,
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
            (GRID_AREA_WIDTH // 2, HEIGHT // 2 - 60)
        )

        draw_text(
            screen,
            small_font,
            "Would you like to play again?",
            (GRID_AREA_WIDTH // 2, HEIGHT // 2 - 15)
        )

        draw_button(screen, small_font, "Yes", yes_button)
        draw_button(screen, small_font, "No", no_button)

        pygame.display.flip()
        clock.tick(FPS)

        await asyncio.sleep(0)


# Grid dimension input

async def get_new_dimension(screen, clock, current_N, allow_cancel=False):
    font = pygame.font.Font(None, 36)
    small_font = pygame.font.Font(None, 30)
    new_N = max(2, min(MAX_N, current_N))
    track = pygame.Rect(70, 290, WIDTH - 140, 12)
    slider_area = track.inflate(48, 64)
    minus = pygame.Rect(120, 355, 100, 65)
    plus = pygame.Rect(WIDTH - 220, 355, 100, 65)
    start_button = pygame.Rect(0, 450, 180, 65)
    cancel_button = pygame.Rect(WIDTH // 2 + 15, 450, 180, 65)
    start_button.centerx = WIDTH // 2 - 105 if allow_cancel else WIDTH // 2
    active = None
    pressed = None

    def set_from_x(x):
        fraction = max(0.0, min(1.0, (x - track.left) / track.width))
        return 2 + round(fraction * (MAX_N - 2))

    def control_at(pos):
        for name, rect in (("minus", minus), ("plus", plus), ("start", start_button), ("cancel", cancel_button)):
            if name == "cancel" and not allow_cancel:
                continue
            if rect.collidepoint(pos):
                return name
        return None

    while True:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                return None
            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    return current_N if allow_cancel else None
                if event.key == pygame.K_RETURN:
                    return new_N
                if event.key in (pygame.K_LEFT, pygame.K_DOWN):
                    new_N = max(2, new_N - 1)
                elif event.key in (pygame.K_RIGHT, pygame.K_UP):
                    new_N = min(MAX_N, new_N + 1)
                continue

            # Handle native touch and mouse input without duplicate touch clicks.
            if event.type in (pygame.FINGERDOWN, pygame.FINGERMOTION, pygame.FINGERUP):
                pointer = ("finger", event.finger_id)
                pos = (event.x * WIDTH, event.y * HEIGHT)
                down = event.type == pygame.FINGERDOWN
                up = event.type == pygame.FINGERUP
            elif event.type in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEMOTION, pygame.MOUSEBUTTONUP):
                if getattr(event, "touch", False):
                    continue
                if event.type != pygame.MOUSEMOTION and event.button != 1:
                    continue
                pointer = ("mouse", 0)
                pos = event.pos
                down = event.type == pygame.MOUSEBUTTONDOWN
                up = event.type == pygame.MOUSEBUTTONUP
            else:
                continue

            if down and active is None:
                active = pointer
                pressed = "slider" if slider_area.collidepoint(pos) else control_at(pos)
                if pressed == "slider":
                    new_N = set_from_x(pos[0])
            elif pointer == active:
                if pressed == "slider":
                    new_N = set_from_x(pos[0])
                if up:
                    if pressed == control_at(pos):
                        if pressed == "minus":
                            new_N = max(2, new_N - 1)
                        elif pressed == "plus":
                            new_N = min(MAX_N, new_N + 1)
                        elif pressed == "start":
                            return new_N
                        elif pressed == "cancel":
                            return current_N
                    active = pressed = None

        screen.fill(BACKGROUND)
        draw_text(screen, font, "Select grid dimension", (WIDTH // 2, 135))
        draw_text(screen, font, f"N: {new_N} x {new_N}", (WIDTH // 2, 220))
        handle_x = track.left + round((new_N - 2) / (MAX_N - 2) * track.width)
        pygame.draw.rect(screen, BUTTON_COLOR, track, border_radius=6)
        pygame.draw.rect(screen, BLUE, (track.left, track.top, handle_x - track.left, track.height), border_radius=6)
        pygame.draw.circle(screen, WHITE, (handle_x, track.centery), 23)
        pygame.draw.circle(screen, BLUE, (handle_x, track.centery), 19)
        draw_text(screen, small_font, "2", (track.left, 335))
        draw_text(screen, small_font, str(MAX_N), (track.right, 335))
        draw_button(screen, font, "-", minus)
        draw_button(screen, font, "+", plus)
        draw_button(screen, small_font, "Start", start_button)
        if allow_cancel:
            draw_button(screen, small_font, "Cancel", cancel_button)
        pygame.display.flip()
        clock.tick(FPS)
        await asyncio.sleep(0)


# Color settings

async def select_colors(screen, clock):
    palette = [(220, 50, 50), (50, 100, 220), (30, 170, 90), (240, 180, 40),
               (155, 75, 220), (240, 110, 35), (35, 190, 200), (230, 90, 160),
               (245, 245, 245), (80, 80, 80), (125, 85, 45), (130, 190, 65)]
    colors = STATE_COLORS.copy()
    font = pygame.font.Font(None, 32)
    tabs = [pygame.Rect(45, 100, 245, 65), pygame.Rect(310, 100, 245, 65)]
    swatches = [pygame.Rect(45 + i % 4 * 130, 190 + i // 4 * 75, 115, 62) for i in range(len(palette))]
    save = pygame.Rect(90, 460, 190, 65)
    cancel = pygame.Rect(320, 460, 190, 65)
    shift = (WIDTH - 600) // 2
    for rect in tabs + swatches + [save, cancel]:
        rect.move_ip(shift, 0)
    selected = 0
    error = ''
    while True:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                return False
            if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                return True
            if event.type == pygame.MOUSEBUTTONUP and event.button == 1:
                pos = event.pos
                if cancel.collidepoint(pos):
                    return True
                if save.collidepoint(pos):
                    if colors[0] != colors[1]:
                        STATE_COLORS[:] = colors
                        return True
                    error = 'Choose two different colors.'
                for i, rect in enumerate(tabs):
                    if rect.collidepoint(pos):
                        selected = i
                for i, rect in enumerate(swatches):
                    if rect.collidepoint(pos):
                        colors[selected] = palette[i]
                        error = ''
        screen.fill(BACKGROUND)
        draw_text(screen, font, 'Choose square colors', (WIDTH // 2, 55))
        for i, rect in enumerate(tabs):
            draw_button(screen, font, f'State {i + 1}', rect)
            pygame.draw.rect(screen, colors[i], (rect.right - 48, rect.y + 18, 30, 30))
            if i == selected:
                pygame.draw.rect(screen, WHITE, rect, 4, border_radius=6)
        for color, rect in zip(palette, swatches):
            pygame.draw.rect(screen, color, rect, border_radius=6)
            if color == colors[selected]:
                pygame.draw.rect(screen, WHITE, rect, 4, border_radius=6)
        draw_text(screen, font, error, (WIDTH // 2, 435))
        draw_button(screen, font, 'Save', save)
        draw_button(screen, font, 'Cancel', cancel)
        pygame.display.flip()
        clock.tick(FPS)
        await asyncio.sleep(0)


def extend_path(path, cell, N):
    if cell is None or not path or cell == path[-1]:
        return
    if len(path) > 1 and cell == path[-2]:
        path.pop()
    elif len(path) < N and cell not in path and is_adjacent(path[-1], cell):
        path.append(cell)


def draw_path(screen, path, cell_size, offset_x, offset_y):
    points = [(offset_x + c * cell_size + cell_size // 2,
               offset_y + r * cell_size + cell_size // 2) for r, c in path]
    if len(points) > 1:
        pygame.draw.lines(screen, BORDER, False, points, 8)
        pygame.draw.lines(screen, WHITE, False, points, 4)
    for point in points:
        pygame.draw.circle(screen, BORDER, point, 6)
        pygame.draw.circle(screen, WHITE, point, 4)


def draw_shape_preview(screen, font, move_history, path, N):
    panel = pygame.Rect(GRID_AREA_WIDTH, STATUS_HEIGHT + 10, PREVIEW_WIDTH - 10, HEIGHT - STATUS_HEIGHT - 20)
    pygame.draw.rect(screen, PANEL_COLOR, panel, border_radius=10)
    pygame.draw.rect(screen, BUTTON_COLOR, panel, 1, border_radius=10)
    #draw_text(screen, font, "Shape", (panel.centerx, panel.top + 25))
    #draw_text(screen, font, f"Moves: {len(move_history)}", (panel.centerx, panel.bottom - 25))
    if not move_history and not path:
        #draw_text(screen, font, "Select squares", panel.center)
        return

    area = panel.inflate(-24, -100)
    scale = min(36, (area.width - 12) / (N - 1), (area.height - 12) / (N - 1))
    center = (N - 1) / 2
    line_width = max(2, min(5, round(scale / 4)))
    radius = max(2, min(5, round(scale / 4)))

    def draw_selection(selection, color):
        points = [(round(area.centerx + (c - center) * scale),
                   round(area.centery + (r - center) * scale)) for r, c in selection]
        if len(points) > 1:
            pygame.draw.lines(screen, color, False, points, line_width)
        for point in points:
            pygame.draw.circle(screen, color, point, radius)

    for selection in move_history:
        draw_selection(selection, WHITE)
    if path:
        draw_selection(path, (130, 200, 255))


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
    colors_button = pygame.Rect(400, 8, 100, 34)
    font = pygame.font.Font(None, 28)
    dimension_font = pygame.font.Font(None, 24)
    moves_made = 0
    start_time = pygame.time.get_ticks()
    elapsed_ms = 0
    won = False

    grid, cell_size, offset_x, offset_y = initialize_game(N)

    max_moves = grid.calculate_max_moves(difficulty)
    start_time = pygame.time.get_ticks()

    path = []
    move_history = []
    last_pos = None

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
                path.clear()
                dragging = False
                paused_at = pygame.time.get_ticks()
                new_N = await get_new_dimension(screen, clock, N, allow_cancel=True)
                if new_N is None:
                    running = False
                    break
                if new_N != N:
                    N = new_N
                    grid, cell_size, offset_x, offset_y = initialize_game(N)
                    move_history = []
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
                path.clear()
                dragging = False
                if dropdown_button.collidepoint(event.pos):
                    dropdown_open = not dropdown_open
                else:
                    chosen = next((name for name, rect in dropdown_options.items() if rect.collidepoint(event.pos)), None)
                    dropdown_open = False
                    if chosen is not None and chosen != difficulty:
                        difficulty = chosen
                        grid, cell_size, offset_x, offset_y = initialize_game(N)
                        move_history = []
                        max_moves = grid.calculate_max_moves(difficulty)
                        moves_made = 0
                        start_time = pygame.time.get_ticks()
                        elapsed_ms = 0
                        won = False
                        game_in_progress = True

            elif event.type == pygame.MOUSEBUTTONUP and event.button == 1 and colors_button.collidepoint(event.pos) and not dragging:
                dropdown_open = False
                paused_at = pygame.time.get_ticks()
                running = await select_colors(screen, clock)
                start_time += pygame.time.get_ticks() - paused_at
                break

            # Begin a path.
            elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1 and game_in_progress:
                cell = get_cell(event.pos, cell_size, N, offset_x, offset_y)
                path = [cell] if cell is not None else []
                dragging = bool(path)
                last_pos = event.pos

            elif event.type in (pygame.MOUSEMOTION, pygame.MOUSEBUTTONUP) and dragging and game_in_progress:
                if event.type == pygame.MOUSEBUTTONUP and event.button != 1:
                    continue
                # Sample intermediate positions so fast straight swipes do not skip cells.
                x, y = event.pos
                px, py = last_pos
                steps = max(1, math.ceil(max(abs(x - px), abs(y - py)) / max(1, cell_size / 4)))
                for i in range(1, steps + 1):
                    pos = (round(px + (x - px) * i / steps), round(py + (y - py) * i / steps))
                    extend_path(path, get_cell(pos, cell_size, N, offset_x, offset_y), N)
                last_pos = event.pos
                if event.type == pygame.MOUSEBUTTONUP:
                    if len(path) >= 2:
                        move_history.append(path.copy())
                        for row, col in path:
                            grid.body[row][col].flip_bit(grid)
                        moves_made += 1
                        won = ((grid.count == N ** 2) or (grid.count == 0))
                        if won or moves_made >= max_moves:
                            game_in_progress = False
                            elapsed_ms = pygame.time.get_ticks() - start_time
                    path.clear()
                    dragging = False

        if not running:
            break

        # Render grid

        selected = set(path)

        screen.fill(BACKGROUND)

        draw_grid(
            screen,
            grid,
            cell_size,
            selected,
            offset_x,
            offset_y
        )

        draw_path(screen, path, cell_size, offset_x, offset_y)
        draw_shape_preview(screen, dimension_font, move_history, path if dragging else [], N)

        if game_in_progress:
            elapsed_ms = pygame.time.get_ticks() - start_time

        draw_status(screen, font, moves_made, max_moves, elapsed_ms)
        draw_button(screen, dimension_font, f"N: {N}", dimension_button)
        draw_button(screen, dimension_font, "Colors", colors_button)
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
                    move_history = []




                    path.clear()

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
