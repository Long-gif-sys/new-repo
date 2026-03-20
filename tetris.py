import random
import sys
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

import pygame


Vec = Tuple[int, int]


GRID_W = 10
GRID_H = 20
CELL = 30
PANEL_W = 220
FPS = 60


BG = (15, 16, 20)
GRID_BG = (22, 24, 30)
GRID_LINE = (34, 37, 46)
TEXT = (230, 232, 240)
SUBTEXT = (160, 165, 185)


COLORS: Dict[str, Tuple[int, int, int]] = {
    "I": (80, 220, 240),
    "O": (240, 220, 90),
    "T": (180, 110, 240),
    "S": (110, 230, 140),
    "Z": (245, 110, 120),
    "J": (110, 150, 245),
    "L": (245, 165, 100),
    "G": (70, 72, 90),  # ghost
}


def rotate_cw(cells: List[Vec]) -> List[Vec]:
    return [(y, -x) for (x, y) in cells]


def rotate_ccw(cells: List[Vec]) -> List[Vec]:
    return [(-y, x) for (x, y) in cells]


PIECES: Dict[str, List[Vec]] = {
    # cells are relative to a pivot at (0,0)
    "I": [(-1, 0), (0, 0), (1, 0), (2, 0)],
    "O": [(0, 0), (1, 0), (0, 1), (1, 1)],
    "T": [(-1, 0), (0, 0), (1, 0), (0, 1)],
    "S": [(-1, 1), (0, 1), (0, 0), (1, 0)],
    "Z": [(-1, 0), (0, 0), (0, 1), (1, 1)],
    "J": [(-1, 0), (0, 0), (1, 0), (-1, 1)],
    "L": [(-1, 0), (0, 0), (1, 0), (1, 1)],
}


KICKS: List[Vec] = [(0, 0), (-1, 0), (1, 0), (0, -1), (-2, 0), (2, 0)]


@dataclass
class Falling:
    kind: str
    x: int
    y: int
    cells: List[Vec]

    def blocks(self) -> List[Vec]:
        return [(self.x + dx, self.y + dy) for dx, dy in self.cells]


def new_bag() -> List[str]:
    bag = list(PIECES.keys())
    random.shuffle(bag)
    return bag


def fits(board: List[List[Optional[str]]], blocks: List[Vec]) -> bool:
    for x, y in blocks:
        if x < 0 or x >= GRID_W or y >= GRID_H:
            return False
        if y >= 0 and board[y][x] is not None:
            return False
    return True


def lock_piece(board: List[List[Optional[str]]], piece: Falling) -> None:
    for x, y in piece.blocks():
        if 0 <= y < GRID_H:
            board[y][x] = piece.kind


def clear_lines(board: List[List[Optional[str]]]) -> int:
    new_rows = [row for row in board if any(cell is None for cell in row)]
    cleared = GRID_H - len(new_rows)
    for _ in range(cleared):
        new_rows.insert(0, [None] * GRID_W)
    board[:] = new_rows
    return cleared


def spawn(kind: str) -> Falling:
    cells = [c for c in PIECES[kind]]
    x = GRID_W // 2
    y = -2
    return Falling(kind=kind, x=x, y=y, cells=cells)


def hard_drop_distance(board: List[List[Optional[str]]], piece: Falling) -> int:
    d = 0
    test = Falling(piece.kind, piece.x, piece.y, piece.cells)
    while True:
        test.y += 1
        if fits(board, test.blocks()):
            d += 1
        else:
            return d


def draw_cell(surf: pygame.Surface, x: int, y: int, color: Tuple[int, int, int], rect: pygame.Rect) -> None:
    rx = rect.left + x * CELL
    ry = rect.top + y * CELL
    r = pygame.Rect(rx, ry, CELL, CELL)
    pygame.draw.rect(surf, color, r, border_radius=6)
    pygame.draw.rect(surf, (0, 0, 0), r, width=2, border_radius=6)


def draw_panel_box(surf: pygame.Surface, r: pygame.Rect) -> None:
    pygame.draw.rect(surf, GRID_BG, r, border_radius=14)
    pygame.draw.rect(surf, GRID_LINE, r, width=2, border_radius=14)


def mini_cells(kind: str) -> List[Vec]:
    cells = PIECES[kind]
    min_x = min(x for x, _ in cells)
    min_y = min(y for _, y in cells)
    return [(x - min_x, y - min_y) for x, y in cells]


def main() -> int:
    pygame.init()
    pygame.display.set_caption("Tetris (pygame)")

    w = GRID_W * CELL + PANEL_W
    h = GRID_H * CELL
    screen = pygame.display.set_mode((w, h))
    clock = pygame.time.Clock()
    font = pygame.font.SysFont("Segoe UI", 18)
    font_big = pygame.font.SysFont("Segoe UI", 28, bold=True)

    grid_rect = pygame.Rect(0, 0, GRID_W * CELL, GRID_H * CELL)
    panel_rect = pygame.Rect(GRID_W * CELL, 0, PANEL_W, h)

    board: List[List[Optional[str]]] = [[None] * GRID_W for _ in range(GRID_H)]

    bag = new_bag()
    queue: List[str] = []
    for _ in range(5):
        if not bag:
            bag = new_bag()
        queue.append(bag.pop())

    current = spawn(queue.pop(0))
    while len(queue) < 5:
        if not bag:
            bag = new_bag()
        queue.append(bag.pop())

    hold: Optional[str] = None
    hold_used = False

    score = 0
    level = 1
    lines = 0

    drop_accum = 0.0
    paused = False
    game_over = False

    def gravity_interval_ms() -> float:
        # simple speed curve
        return max(80.0, 650.0 - (level - 1) * 45.0)

    def try_spawn_next() -> None:
        nonlocal current, hold_used, game_over, bag
        nxt = queue.pop(0)
        current = spawn(nxt)
        hold_used = False
        while len(queue) < 5:
            if not bag:
                bag = new_bag()
            queue.append(bag.pop())
        if not fits(board, current.blocks()):
            game_over = True

    def try_rotate(dir_: int) -> None:
        nonlocal current
        if current.kind == "O":
            return
        rotated = rotate_cw(current.cells) if dir_ > 0 else rotate_ccw(current.cells)
        for kx, ky in KICKS:
            test = Falling(current.kind, current.x + kx, current.y + ky, rotated)
            if fits(board, test.blocks()):
                current = test
                return

    def try_move(dx: int, dy: int) -> bool:
        nonlocal current
        test = Falling(current.kind, current.x + dx, current.y + dy, current.cells)
        if fits(board, test.blocks()):
            current = test
            return True
        return False

    def do_lock_and_clear() -> None:
        nonlocal score, level, lines
        lock_piece(board, current)
        cleared = clear_lines(board)
        if cleared:
            lines += cleared
            score += [0, 100, 300, 500, 800][cleared] * level
            level = 1 + lines // 10
        else:
            score += 10

    def do_hold() -> None:
        nonlocal hold, current, hold_used
        if hold_used:
            return
        hold_used = True
        if hold is None:
            hold = current.kind
            try_spawn_next()
        else:
            hold, current = current.kind, spawn(hold)
            if not fits(board, current.blocks()):
                # cannot swap safely -> revert swap and game over
                hold, current = current.kind, spawn(hold)

    running = True
    while running:
        dt_ms = clock.tick(FPS)
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    running = False
                elif event.key == pygame.K_p and not game_over:
                    paused = not paused
                elif game_over:
                    if event.key == pygame.K_r:
                        return main()
                elif not paused:
                    if event.key in (pygame.K_LEFT, pygame.K_a):
                        try_move(-1, 0)
                    elif event.key in (pygame.K_RIGHT, pygame.K_d):
                        try_move(1, 0)
                    elif event.key in (pygame.K_DOWN, pygame.K_s):
                        if try_move(0, 1):
                            score += 1
                    elif event.key == pygame.K_SPACE:
                        dist = hard_drop_distance(board, current)
                        current.y += dist
                        score += dist * 2
                        do_lock_and_clear()
                        try_spawn_next()
                    elif event.key in (pygame.K_UP, pygame.K_x):
                        try_rotate(1)
                    elif event.key == pygame.K_z:
                        try_rotate(-1)
                    elif event.key == pygame.K_c:
                        do_hold()

        if not paused and not game_over:
            drop_accum += dt_ms
            interval = gravity_interval_ms()
            while drop_accum >= interval:
                drop_accum -= interval
                if not try_move(0, 1):
                    do_lock_and_clear()
                    try_spawn_next()
                    break

        # draw
        screen.fill(BG)

        # grid background
        pygame.draw.rect(screen, GRID_BG, grid_rect)
        for x in range(GRID_W + 1):
            pygame.draw.line(
                screen,
                GRID_LINE,
                (x * CELL, 0),
                (x * CELL, GRID_H * CELL),
                1,
            )
        for y in range(GRID_H + 1):
            pygame.draw.line(
                screen,
                GRID_LINE,
                (0, y * CELL),
                (GRID_W * CELL, y * CELL),
                1,
            )

        # locked cells
        for y in range(GRID_H):
            for x in range(GRID_W):
                kind = board[y][x]
                if kind:
                    draw_cell(screen, x, y, COLORS[kind], grid_rect)

        # ghost
        if not game_over:
            dist = hard_drop_distance(board, current)
            ghost_y = current.y + dist
            ghost_blocks = [(current.x + dx, ghost_y + dy) for dx, dy in current.cells]
            for gx, gy in ghost_blocks:
                if 0 <= gy < GRID_H:
                    c = COLORS["G"]
                    rx = grid_rect.left + gx * CELL
                    ry = grid_rect.top + gy * CELL
                    r = pygame.Rect(rx + 5, ry + 5, CELL - 10, CELL - 10)
                    pygame.draw.rect(screen, c, r, width=2, border_radius=6)

        # current
        if not game_over:
            for x, y in current.blocks():
                if y >= 0:
                    draw_cell(screen, x, y, COLORS[current.kind], grid_rect)

        # side panel
        pygame.draw.rect(screen, BG, panel_rect)
        pad = 16
        x0 = panel_rect.left + pad
        y0 = pad

        title = font_big.render("TETRIS", True, TEXT)
        screen.blit(title, (x0, y0))
        y0 += 40

        stat = font.render(f"Score: {score}", True, TEXT)
        screen.blit(stat, (x0, y0))
        y0 += 24
        stat = font.render(f"Level: {level}", True, TEXT)
        screen.blit(stat, (x0, y0))
        y0 += 24
        stat = font.render(f"Lines: {lines}", True, TEXT)
        screen.blit(stat, (x0, y0))
        y0 += 32

        # next
        next_box = pygame.Rect(x0, y0, PANEL_W - pad * 2, 140)
        draw_panel_box(screen, next_box)
        screen.blit(font.render("Next", True, SUBTEXT), (next_box.left + 12, next_box.top + 10))
        for i, kind in enumerate(queue[:5]):
            cells = mini_cells(kind)
            ox = next_box.left + 20
            oy = next_box.top + 34 + i * 22
            for cx, cy in cells:
                r = pygame.Rect(ox + cx * 14, oy + cy * 14, 13, 13)
                pygame.draw.rect(screen, COLORS[kind], r, border_radius=4)
                pygame.draw.rect(screen, (0, 0, 0), r, width=1, border_radius=4)
        y0 += 154

        # hold
        hold_box = pygame.Rect(x0, y0, PANEL_W - pad * 2, 92)
        draw_panel_box(screen, hold_box)
        screen.blit(font.render("Hold (C)", True, SUBTEXT), (hold_box.left + 12, hold_box.top + 10))
        if hold:
            cells = mini_cells(hold)
            ox = hold_box.left + 20
            oy = hold_box.top + 40
            for cx, cy in cells:
                r = pygame.Rect(ox + cx * 18, oy + cy * 18, 17, 17)
                pygame.draw.rect(screen, COLORS[hold], r, border_radius=5)
                pygame.draw.rect(screen, (0, 0, 0), r, width=1, border_radius=5)

        # footer help
        help_y = panel_rect.bottom - 120
        help_lines = [
            "←/→ Move   ↓ Soft drop",
            "Space Hard drop",
            "Up/X CW   Z CCW",
            "C Hold    P Pause",
            "Esc Quit",
        ]
        for s in help_lines:
            t = font.render(s, True, SUBTEXT)
            screen.blit(t, (x0, help_y))
            help_y += 20

        if paused and not game_over:
            overlay = pygame.Surface((grid_rect.width, grid_rect.height), pygame.SRCALPHA)
            overlay.fill((0, 0, 0, 140))
            screen.blit(overlay, (0, 0))
            t = font_big.render("PAUSED", True, TEXT)
            screen.blit(t, (grid_rect.centerx - t.get_width() // 2, grid_rect.centery - 20))

        if game_over:
            overlay = pygame.Surface((grid_rect.width, grid_rect.height), pygame.SRCALPHA)
            overlay.fill((0, 0, 0, 170))
            screen.blit(overlay, (0, 0))
            t = font_big.render("GAME OVER", True, TEXT)
            screen.blit(t, (grid_rect.centerx - t.get_width() // 2, grid_rect.centery - 30))
            t2 = font.render("Press R to restart", True, SUBTEXT)
            screen.blit(t2, (grid_rect.centerx - t2.get_width() // 2, grid_rect.centery + 10))

        pygame.display.flip()

    pygame.quit()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

