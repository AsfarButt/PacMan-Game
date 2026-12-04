"""tools/sim_balance.py – Ghost speed tuning and balance simulator (PRD 4.3).

Usage:
    python tools/sim_balance.py [--games N] [--seed N] [--max-ticks N]

Runs N seeded games with a simple scripted Pac-Man across ghost_speed_percent
values 50, 60, 70, 80, 90 and prints win rate, average lives lost, and game length.
"""

from __future__ import annotations
import argparse
import random
import sys
from pathlib import Path

# Add project root to sys.path
sys.path.insert(0, str(Path(__file__).parent.parent))

from engine.config import GameConfig
from engine.game import Game
from engine.maze import load_maze
from engine.types import Direction, Status
from ai.registry import build_brains, build_frightened_brains


class ScriptedPacman:
    """Simple scripted Pac-Man: collects pellets, avoids ghosts within 3 steps."""

    def __init__(self, seed: int = 42) -> None:
        self.rng = random.Random(seed)

    def act(self, game: Game) -> Direction:
        view = game.view()
        pm_pos = view.pacman_pos
        maze = view.maze
        _ = list(view.ghost_positions)

        # Candidate directions
        candidates = []
        for d in [Direction.UP, Direction.DOWN, Direction.LEFT, Direction.RIGHT]:
            nxt = (pm_pos[0] + d.dr, pm_pos[1] + d.dc)
            if maze.in_bounds(nxt) and maze.is_pacman_walkable(nxt):
                candidates.append((d, nxt))

        if not candidates:
            return Direction.NONE

        # Filter out tiles within 3 Manhattan steps of any non-frightened released ghost
        safe_candidates = []
        for d, nxt in candidates:
            too_close = False
            for ghost in game.state.ghosts:
                if ghost.released and not ghost.frightened and not ghost.respawning:
                    dist = abs(nxt[0] - ghost.pos[0]) + abs(nxt[1] - ghost.pos[1])
                    if dist <= 3:
                        too_close = True
                        break
            if not too_close:
                safe_candidates.append((d, nxt))

        choices = safe_candidates if safe_candidates else candidates

        # Pick choice closest to nearest pellet
        pellets = game.state.pellets
        if pellets and len(choices) > 1:
            best_d = choices[0][0]
            best_dist = 999999
            # Sample subset of pellets for speed
            sample_pellets = list(pellets)[:30]
            for d, nxt in choices:
                min_p_dist = min(abs(nxt[0] - pr) + abs(nxt[1] - pc) for pr, pc in sample_pellets)
                if min_p_dist < best_dist:
                    best_dist = min_p_dist
                    best_d = d
            return best_d

        return self.rng.choice(choices)[0]


def run_balance_sim(games: int = 10, seed: int = 42, max_ticks: int = 2000) -> None:
    maze_path = Path(__file__).parent.parent / "maze" / "maze_v2.txt"
    maze = load_maze(maze_path)

    speeds = [50, 60, 70, 80, 90]
    print(f"Running Balance Simulation ({games} games per speed, max_ticks={max_ticks}, seed={seed})...\n")
    print(f"{'Ghost Speed':<12} | {'Win Rate':<10} | {'Avg Lives Lost':<16} | {'Avg Ticks':<12}")
    print("-" * 58)

    for spd in speeds:
        wins = 0
        total_lives_lost = 0
        total_ticks = 0

        for g_idx in range(games):
            g_seed = seed + g_idx * 100
            config = GameConfig(
                seed=g_seed,
                ghost_speed_percent=spd,
            )
            brains = build_brains(config, seed=g_seed)
            frightened_brains = build_frightened_brains(config, seed=g_seed)
            game = Game(maze, config, brains, seed=g_seed, frightened_brains=frightened_brains)
            player = ScriptedPacman(seed=g_seed)

            for tick in range(max_ticks):
                if game.state.status != Status.RUNNING:
                    break
                d = player.act(game)
                game.step(d)

            if game.state.status == Status.WON:
                wins += 1
            lives_lost = config.lives - game.state.lives
            total_lives_lost += lives_lost
            total_ticks += game.state.tick

        win_rate = (wins / games) * 100
        avg_lives_lost = total_lives_lost / games
        avg_ticks = total_ticks / games

        print(f"{spd:>3}% ({spd/100:.2f}x)   | {win_rate:>8.1f}% | {avg_lives_lost:>14.2f}  | {avg_ticks:>10.1f}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Simulate balance across ghost speeds")
    parser.add_argument("--games", type=int, default=10, help="Number of games per speed")
    parser.add_argument("--seed", type=int, default=42, help="RNG seed")
    parser.add_argument("--max-ticks", type=int, default=2000, help="Max ticks per game")
    args = parser.parse_args()
    run_balance_sim(games=args.games, seed=args.seed, max_ticks=args.max_ticks)
