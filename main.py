"""
main.py – Entry point: parses CLI flags and launches the pygame GUI.

Usage:
    python main.py [--seed N] [--tile N] [--tick-rate N] [--no-anim] [--no-fit]
                   [--shapes] [--plain-walls] [--bg auto|procedural|image]
"""

import argparse
import atexit
import sys
from pathlib import Path

# Add project root to sys.path so all packages resolve correctly.
sys.path.insert(0, str(Path(__file__).parent))

from engine.config import GameConfig
from engine.maze import load_maze
from engine.checkpoints import load_or_generate_checkpoints
from engine.persistence import HistoryStore
from engine.checkpoints import maze_layout_sha1
from engine.game import Game
from ai.registry import build_brains, build_frightened_brains
from gui.app import run


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Pac-Man AI with adaptive interceptors")
    p.add_argument("--seed",        type=int, default=42,    help="RNG seed")
    p.add_argument("--tile-size",   type=int, default=None,  help="Fixed tile size in pixels (override)")
    p.add_argument("--tile",        type=int, default=None,  help="Alias for --tile-size")
    p.add_argument("--tick-rate",   type=int, default=32,    help="Game ticks per second (default: 32)")
    p.add_argument("--no-anim",     action="store_true",     help="Disable smooth animation")
    p.add_argument("--no-fit",      action="store_true",     help="Disable auto-fitting tile size to screen")
    p.add_argument("--shapes",      action="store_true",     help="Force procedural fallback shapes (no sprite images)")
    p.add_argument("--plain-walls", action="store_true",     help="Force filled blue square walls (Prompt 2 look)")
    p.add_argument("--bg",          type=str, default="auto", choices=["auto", "procedural", "image"],
                   help="Background renderer: 'auto' (image if present), 'procedural', or 'image'")
    p.add_argument("--turn-buffer-ms", type=int, default=300, help="Turn buffer duration in ms (default: 300)")
    p.add_argument("--autostart",      action="store_true",     help="Start immediately without waiting in READY phase")
    p.add_argument("--panel",          type=str, default="auto", choices=["auto", "side", "bottom"],
                   help="Panel placement: 'auto', 'side', or 'bottom' (default: auto)")
    p.add_argument("--windowed",       action="store_true",     help="Start in a resizable window instead of fullscreen")
    p.add_argument("--reset-history", action="store_true", help="Immediately reset learned Markov history")
    return p.parse_args()


def main() -> None:
    args = parse_args()

    maze_path = Path(__file__).parent / "maze" / "maze.txt"
    maze = load_maze(maze_path)

    config = GameConfig(seed=args.seed)
    config.ticks_per_second = args.tick_rate
    config.turn_buffer_ticks = round(args.turn_buffer_ms / 1000.0 * args.tick_rate) if args.turn_buffer_ms > 0 else 0
    brains = build_brains(config, seed=args.seed)
    frightened_brains = build_frightened_brains(config, seed=args.seed)
    checkpoints = load_or_generate_checkpoints(
        maze, config.data_dir_path, config.CHECKPOINTS_FILE,
        config.CHECKPOINT_MIN_SPACING, config.CHECKPOINT_MIRROR,
    )
    history = HistoryStore(
        config.data_dir_path / config.HISTORY_FILE,
        config.data_dir_path / config.HISTORY_BACKUP,
        maze_layout_sha1(maze), config.HISTORY_DECAY,
    )
    history.load()
    history.model.rng.seed(args.seed + 2000)
    if args.reset_history:
        history.reset()
        print("[history] reset by --reset-history")
    atexit.register(history.save)
    game = Game(
        maze, config, brains, seed=args.seed,
        frightened_brains=frightened_brains,
        checkpoints=checkpoints,
        markov_model=history.model,
    )
    game.history_store = history
    game.history_message = history.last_notice

    effective_tile = args.tile_size if args.tile_size is not None else args.tile

    run(
        game=game,
        maze=maze,
        requested_tile_size=effective_tile,
        tick_rate=args.tick_rate,
        animate=not args.no_anim,
        auto_fit=not args.no_fit,
        force_shapes=args.shapes,
        plain_walls=args.plain_walls,
        bg_mode=args.bg,
        turn_buffer_ms=args.turn_buffer_ms,
        autostart=args.autostart,
        panel_mode=args.panel,
        windowed=args.windowed,
    )


if __name__ == "__main__":
    main()
