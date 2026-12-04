"""
tools/text_play.py – ASCII renderer and headless game runner.

Usage:
    python tools/text_play.py [--ticks N] [--seed N]

Renders the game state as ASCII every 10 ticks.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from engine.config import GameConfig
from engine.game import Game
from engine.maze import Maze, load_maze
from engine.state import GameState
from ai.registry import build_brains
from ai.player import RandomPlayer


def render_ascii(state: GameState, maze: Maze) -> str:
    """Return the maze as an ASCII string.

    Legend:
      C  – Pac-Man
      1-4 – ghost ids + 1 (1=Blinky, 2=Pinky, 3=Inky, 4=Clyde)
      .  – pellet
      #  – wall
      -  – door
      (space) – empty floor / house
    """
    ghost_map: dict[tuple[int, int], str] = {
        g.pos: str(g.id + 1) for g in state.ghosts
    }

    lines = []
    for r in range(maze.rows):
        row_chars = []
        for c in range(maze.cols):
            pos = (r, c)
            tile = maze.tile(pos)
            if pos == state.pacman.pos:
                row_chars.append("C")
            elif pos in ghost_map:
                row_chars.append(ghost_map[pos])
            elif tile.wall:
                row_chars.append("#")
            elif tile.door:
                row_chars.append("-")
            elif pos in state.pellets:
                row_chars.append(".")
            else:
                row_chars.append(" ")
        lines.append("".join(row_chars))
    return "\n".join(lines)


def run_headless(ticks: int = 50, seed: int = 1, print_every: int = 10) -> None:
    """Run a headless game and print ASCII frames periodically."""
    maze_path = Path(__file__).parent.parent / "maze" / "maze.txt"
    maze = load_maze(maze_path)
    config = GameConfig(seed=seed)
    brains = build_brains(config, seed=seed)
    game = Game(maze, config, brains, seed=seed)
    player = RandomPlayer(seed=seed)

    for tick in range(ticks):
        direction = player.act(game.view())
        game.step(direction)
        if tick % print_every == 0 or tick == ticks - 1:
            print(f"\n--- Tick {game.state.tick} | Score {game.state.score} | Lives {game.state.lives} ---")
            print(render_ascii(game.state, maze))

    s = game.state
    print(f"\nFinal: tick={s.tick} score={s.score} lives={s.lives} status={s.status.name}")


if __name__ == "__main__":
    import argparse
    p = argparse.ArgumentParser()
    p.add_argument("--ticks", type=int, default=50)
    p.add_argument("--seed",  type=int, default=1)
    args = p.parse_args()
    run_headless(ticks=args.ticks, seed=args.seed)
