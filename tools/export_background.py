"""
tools/export_background.py – Export high-resolution procedural background to PNG.

Usage:
    python tools/export_background.py [--size 1800] [--out assets/background_procedural.png]
"""

from __future__ import annotations
import argparse
import sys
from pathlib import Path
import pygame

sys.path.insert(0, str(Path(__file__).parent.parent))

from engine.maze import load_maze
from gui.background import build_background


def main() -> None:
    parser = argparse.ArgumentParser(description="Export procedural Pac-Man background image")
    parser.add_argument("--size", type=int, default=1800, help="Image dimension (must be multiple of 45)")
    parser.add_argument("--out", type=str, default="assets/background_procedural.png", help="Output PNG path")
    args = parser.parse_args()

    maze_path = Path(__file__).parent.parent / "maze" / "maze.txt"
    maze = load_maze(maze_path)

    if args.size % maze.cols != 0:
        print(f"Error: --size ({args.size}) must be an exact multiple of {maze.cols} (e.g. {maze.cols * 20}, {maze.cols * 40}).")
        sys.exit(1)

    tile = args.size // maze.cols
    print(f"Rendering procedural background: {args.size}x{args.size} px (tile size: {tile}px)...")

    pygame.init()
    surf = build_background(maze, tile)

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    pygame.image.save(surf, str(out_path))
    print(f"Saved background to {out_path} ({out_path.stat().st_size // 1024} KB) ✓")


if __name__ == "__main__":
    main()
