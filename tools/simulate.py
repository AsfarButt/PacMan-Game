"""
tools/simulate.py – Headless fuzzer / stress tester with search analytics.

Runs many games with PlayerAgent (RandomPlayer or IdlePlayer) and configured brains.
Reports games won / lost / timed out, power pellets eaten, ghosts eaten,
illegal brain moves, exceptions, and per-ghost metrics:
maze distance to Pac-Man, plan ms, nodes expanded, and oscillation_ratio.

Usage:
    python tools/simulate.py [--games N] [--max-ticks N] [--brains B1,B2,B3,B4] [--player random|idle]
"""

from __future__ import annotations
import argparse
import sys
import traceback
from pathlib import Path

# Add project root to sys.path
sys.path.insert(0, str(Path(__file__).parent.parent))

from engine.config import GameConfig
from engine.game import Game
from engine.maze import load_maze
from engine.metrics import bfs_distances
from engine.types import GhostEaten, PowerPelletEaten, Status
from ai.player import IdlePlayer, RandomPlayer
from ai.registry import build_brains, build_frightened_brains

GHOST_NAMES = ["blinky", "pinky", "inky", "clyde"]


def simulate(
    num_games: int = 20,
    max_ticks: int = 8000,
    brain_str: str = "bfs,dfs,ucs,astar",
    player_type: str = "random",
) -> None:
    maze_path = Path(__file__).parent.parent / "maze" / "maze.txt"
    maze = load_maze(maze_path)

    brain_list = [b.strip() for b in brain_str.split(",")]
    if len(brain_list) != 4:
        raise ValueError("Must provide exactly 4 comma-separated brain names.")

    ghost_brains = {
        GHOST_NAMES[i]: brain_list[i] for i in range(4)
    }

    won = 0
    lost = 0
    timed_out = 0
    total_ticks = 0
    total_illegal = 0
    total_power_pellets = 0
    total_ghosts_eaten = 0
    exceptions: list[str] = []

    # Per-ghost metric accumulators
    ghost_stats = {
        i: {
            "maze_dist_sum": 0.0,
            "dist_samples": 0,
            "plan_ms_sum": 0.0,
            "nodes_sum": 0.0,
            "plans_count": 0,
            "oscillation_moves": 0,
            "total_moves": 0,
        }
        for i in range(4)
    }

    for game_num in range(num_games):
        seed = game_num + 1_000_000
        config = GameConfig(
            seed=seed,
            ghost_brains=dict(ghost_brains),
        )
        brains = build_brains(config, seed=seed)
        frightened_brains = build_frightened_brains(config, seed=seed)
        game = Game(maze, config, brains, seed=seed, frightened_brains=frightened_brains)

        if player_type == "idle":
            player = IdlePlayer()
        else:
            player = RandomPlayer(seed=seed)

        pos_history: dict[int, list[tuple[int, int]]] = {
            i: [game.state.ghosts[i].pos] for i in range(4)
        }

        try:
            for _ in range(max_ticks):
                if game.state.status != Status.RUNNING:
                    break

                direction = player.act(game.view())
                events = game.step(direction)

                for ev in events:
                    if isinstance(ev, PowerPelletEaten):
                        total_power_pellets += 1
                    elif isinstance(ev, GhostEaten):
                        total_ghosts_eaten += 1

                # Record per-ghost stats on ghost moves
                dist_map = bfs_distances(maze, game.state.pacman.pos)

                for ghost in game.state.ghosts:
                    gid = ghost.id
                    if ghost.released and not ghost.frightened:
                        curr_pos = ghost.pos
                        hist = pos_history[gid]

                        # Check if ghost actually moved this tick (Prompt 3 Section 3.4)
                        if curr_pos != hist[-1]:
                            ghost_stats[gid]["total_moves"] += 1
                            if len(hist) >= 2 and curr_pos == hist[-2]:
                                ghost_stats[gid]["oscillation_moves"] += 1
                            hist.append(curr_pos)

                        if curr_pos in dist_map:
                            ghost_stats[gid]["maze_dist_sum"] += dist_map[curr_pos]
                            ghost_stats[gid]["dist_samples"] += 1

                        brain = brains.get(gid)
                        if brain and hasattr(brain, "stats") and brain.stats:
                            if brain.stats.planned_at_tick == game.state.tick - 1:
                                ghost_stats[gid]["plan_ms_sum"] += brain.stats.plan_ms
                                ghost_stats[gid]["nodes_sum"] += brain.stats.nodes_expanded
                                ghost_stats[gid]["plans_count"] += 1

            s = game.state
            total_ticks += s.tick
            total_illegal += game.illegal_brain_moves

            if s.status == Status.WON:
                won += 1
            elif s.status == Status.LOST:
                lost += 1
            else:
                timed_out += 1

        except Exception:
            exceptions.append(f"Game {game_num}: {traceback.format_exc()}")
            if len(exceptions) >= 5:
                break

    print(f"Games:              {num_games}")
    print(f"Won:                {won}")
    print(f"Lost:               {lost}")
    print(f"Timed out:          {timed_out}")
    print(f"Avg ticks:          {total_ticks / max(1, num_games):.1f}")
    print(f"Power pellets eaten:{total_power_pellets} (avg {total_power_pellets / max(1, num_games):.2f}/game)")
    print(f"Ghosts eaten:       {total_ghosts_eaten} (avg {total_ghosts_eaten / max(1, num_games):.2f}/game)")
    print(f"Illegal moves:      {total_illegal}")
    print(f"Exceptions:         {len(exceptions)}")
    for e in exceptions:
        print(e)

    print("\n--- Per-Ghost Averages ---")
    print(f"{'Ghost':<8} | {'Algo':<6} | {'Avg Maze Dist':<13} | {'Avg Plan ms':<11} | {'Avg Nodes':<10} | {'Oscillation Ratio':<17}")
    print("-" * 78)
    for i in range(4):
        name = GHOST_NAMES[i]
        algo = ghost_brains[name]
        st = ghost_stats[i]
        avg_dist = st["maze_dist_sum"] / max(1, st["dist_samples"])
        avg_ms = st["plan_ms_sum"] / max(1, st["plans_count"])
        avg_nodes = st["nodes_sum"] / max(1, st["plans_count"])
        osc_ratio = st["oscillation_moves"] / max(1, st["total_moves"])
        print(f"{name.capitalize():<8} | {algo:<6} | {avg_dist:<13.2f} | {avg_ms:<11.3f} | {avg_nodes:<10.2f} | {osc_ratio:<17.3%}")

    if exceptions or total_illegal > 0:
        sys.exit(1)
    print("\nOK – simulation finished with 0 exceptions and 0 illegal brain moves.")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="Headless simulation benchmark")
    p.add_argument("--games",     type=int, default=20)
    p.add_argument("--max-ticks", type=int, default=8000)
    p.add_argument("--brains",    type=str, default="bfs,dfs,ucs,astar")
    p.add_argument("--player",    type=str, choices=["random", "idle"], default="random")
    args = p.parse_args()
    simulate(args.games, args.max_ticks, args.brains, args.player)
