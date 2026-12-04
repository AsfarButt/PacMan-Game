"""
tools/sprite_preview.py – Calibration tool for ghost eyes and sprite inspector.

Displays all ghost sprites with directional eyes, scared and flash states,
and Pac-Man mouth frames.

Controls:
  Left / Right : Adjust eye spacing
  Up / Down    : Adjust eye height
  - / =        : Adjust eye radius
  , / .        : Adjust pupil radius
  Space        : Cycle direction (RIGHT, DOWN, LEFT, UP)
  Enter        : Save calibrated eye geometry to assets/sprites/sprites.json
  Esc          : Quit
"""

from __future__ import annotations
import json
import sys
from pathlib import Path
import pygame

sys.path.insert(0, str(Path(__file__).parent.parent))

from engine.types import Direction
from gui.assets import AssetStore
from gui.ghost_face import DEFAULT_EYE_CFG, eye_geometry
from gui.theme import EYE_WHITE_COLOR, PUPIL_COLOR

SPRITES_JSON = Path(__file__).parent.parent / "assets" / "sprites" / "sprites.json"
DIRS = [Direction.RIGHT, Direction.DOWN, Direction.LEFT, Direction.UP]


def main() -> None:
    pygame.init()
    tile = 64
    store = AssetStore(tile=tile, force_shapes=False)

    cfg = dict(store.eye_cfg if store.eye_cfg else DEFAULT_EYE_CFG)
    # Ensure all required keys exist
    for k, v in DEFAULT_EYE_CFG.items():
        if k not in cfg:
            cfg[k] = v if not isinstance(v, list) else list(v)

    dir_idx = 0
    font = pygame.font.SysFont("monospace", 14)
    font_bold = pygame.font.SysFont("monospace", 15, bold=True)

    win_w = 700
    win_h = 520
    screen = pygame.display.set_mode((win_w, win_h))
    pygame.display.set_caption("Ghost Eye Calibration Tool – Step 3")
    clock = pygame.time.Clock()

    running = True
    msg = ""

    while running:
        clock.tick(30)
        curr_dir = DIRS[dir_idx]

        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    running = False
                elif event.key == pygame.K_SPACE:
                    dir_idx = (dir_idx + 1) % len(DIRS)
                elif event.key == pygame.K_LEFT:
                    # Eye spacing narrower: move left eye right, right eye left
                    cfg["eye_left"][0] = round(min(0.48, cfg["eye_left"][0] + 0.01), 3)
                    cfg["eye_right"][0] = round(max(0.52, cfg["eye_right"][0] - 0.01), 3)
                elif event.key == pygame.K_RIGHT:
                    # Eye spacing wider
                    cfg["eye_left"][0] = round(max(0.20, cfg["eye_left"][0] - 0.01), 3)
                    cfg["eye_right"][0] = round(min(0.80, cfg["eye_right"][0] + 0.01), 3)
                elif event.key == pygame.K_UP:
                    # Move eyes up
                    cfg["eye_left"][1] = round(max(0.20, cfg["eye_left"][1] - 0.01), 3)
                    cfg["eye_right"][1] = round(max(0.20, cfg["eye_right"][1] - 0.01), 3)
                elif event.key == pygame.K_DOWN:
                    # Move eyes down
                    cfg["eye_left"][1] = round(min(0.70, cfg["eye_left"][1] + 0.01), 3)
                    cfg["eye_right"][1] = round(min(0.70, cfg["eye_right"][1] + 0.01), 3)
                elif event.key in (pygame.K_MINUS, pygame.K_KP_MINUS):
                    cfg["eye_radius"] = round(max(0.05, cfg["eye_radius"] - 0.005), 3)
                elif event.key in (pygame.K_EQUALS, pygame.K_PLUS, pygame.K_KP_PLUS):
                    cfg["eye_radius"] = round(min(0.25, cfg["eye_radius"] + 0.005), 3)
                elif event.key == pygame.K_COMMA:
                    cfg["pupil_radius"] = round(max(0.02, cfg["pupil_radius"] - 0.005), 3)
                elif event.key == pygame.K_PERIOD:
                    cfg["pupil_radius"] = round(min(0.12, cfg["pupil_radius"] + 0.005), 3)
                elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                    # Save to sprites.json
                    data = {"ghost": cfg}
                    SPRITES_JSON.write_text(json.dumps(data, indent=2), encoding="utf-8")
                    msg = "Saved to sprites.json ✓"

        screen.fill((20, 20, 28))

        # Title
        t = font_bold.render("Ghost Eye Calibration & Sprite Preview", True, (255, 220, 50))
        screen.blit(t, (20, 15))

        # Row 1: The 4 normal ghosts with calibrated eyes
        ghost_names = ["blinky", "pinky", "inky", "clyde"]
        geo = eye_geometry(tile, cfg, curr_dir)

        for i, name in enumerate(ghost_names):
            gx = 30 + i * (tile + 40)
            gy = 60
            surf = store.get_ghost(name)
            if surf is not None:
                screen.blit(surf, (gx, gy))
            else:
                pygame.draw.rect(screen, (80, 80, 80), (gx, gy, tile, tile))

            # Draw code-drawn eyes on top
            for eye in (geo.left, geo.right):
                # Sclera
                ex = round(gx + eye.center_x)
                ey = round(gy + eye.center_y)
                rx = round(eye.radius_x)
                ry = round(eye.radius_y)
                pygame.draw.ellipse(screen, EYE_WHITE_COLOR, pygame.Rect(ex - rx, ey - ry, rx * 2, ry * 2))
                # Pupil
                px = round(gx + eye.pupil_x)
                py = round(gy + eye.pupil_y)
                pr = round(eye.pupil_radius)
                pygame.draw.circle(screen, PUPIL_COLOR, (px, py), pr)

            lbl = font.render(name.capitalize(), True, (200, 200, 200))
            screen.blit(lbl, (gx + 8, gy + tile + 8))

        # Row 2: Scared and Flash ghosts
        scared_surf = store.get_scared(flash=False)
        flash_surf = store.get_scared(flash=True)
        if scared_surf is not None:
            screen.blit(scared_surf, (480, 60))
            lbl = font.render("Scared", True, (100, 160, 255))
            screen.blit(lbl, (485, 60 + tile + 8))
        if flash_surf is not None:
            screen.blit(flash_surf, (570, 60))
            lbl = font.render("Flash", True, (240, 240, 255))
            screen.blit(lbl, (580, 60 + tile + 8))

        # Row 3: Pac-Man frames (facing current direction)
        pm_y = 180
        t_pm = font_bold.render("Pac-Man Frames (Direction: " + curr_dir.name + ")", True, (255, 220, 50))
        screen.blit(t_pm, (20, pm_y))

        dir_str = curr_dir.name.lower()
        if dir_str == "none":
            dir_str = "right"
        for frame_idx in range(4):
            pm_x = 30 + frame_idx * (tile + 40)
            pm_surf = store.get_pacman(dir_str, frame_idx / 3.0)
            if pm_surf is not None:
                screen.blit(pm_surf, (pm_x, pm_y + 30))
            else:
                # Draw procedural pacman
                cx = pm_x + tile / 2.0
                cy = pm_y + 30 + tile / 2.0
                rad = tile * 0.44
                pygame.draw.circle(screen, (255, 220, 0), (round(cx), round(cy)), round(rad))

        # Config details & Controls
        panel_y = 290
        pygame.draw.rect(screen, (30, 32, 44), (20, panel_y, win_w - 40, 190), border_radius=6)

        c1 = font.render(f"Direction : {curr_dir.name} [Space to cycle]", True, (120, 240, 120))
        c2 = font.render(f"eye_left  : {cfg['eye_left']}   eye_right: {cfg['eye_right']}  [Arrows]", True, (220, 220, 220))
        c3 = font.render(f"eye_radius: {cfg['eye_radius']:.3f} [- / = to adjust]", True, (220, 220, 220))
        c4 = font.render(f"pupil_rad : {cfg['pupil_radius']:.3f} [, / . to adjust]", True, (220, 220, 220))
        c5 = font.render(f"pupil_trav: {cfg['pupil_travel']:.3f}", True, (220, 220, 220))
        c6 = font_bold.render("Press Enter to save to sprites.json | Esc to exit", True, (255, 180, 50))

        screen.blit(c1, (35, panel_y + 12))
        screen.blit(c2, (35, panel_y + 38))
        screen.blit(c3, (35, panel_y + 64))
        screen.blit(c4, (35, panel_y + 90))
        screen.blit(c5, (35, panel_y + 116))
        screen.blit(c6, (35, panel_y + 148))

        if msg:
            m_lbl = font_bold.render(msg, True, (80, 255, 100))
            screen.blit(m_lbl, (420, panel_y + 148))

        pygame.display.flip()

    pygame.quit()


if __name__ == "__main__":
    main()
