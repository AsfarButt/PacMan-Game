"""tools/plan_timing.py – Planning performance benchmark (PRD 4.4).

Usage:
    python tools/plan_timing.py [--pairs N] [--seed N]

Runs every algorithm from several start/goal pairs on the real maze (with mud)
and prints average and worst planning time in ms.
"""

from __future__ import annotations
import argparse
import random
import sys
import time
from pathlib import Path

# Add project root to sys.path
sys.path.insert(0, str(Path(__file__).parent.parent))

from engine.maze import load_maze
from ai.grid_graph import make_ghost_neighbors, make_manhattan_heuristic
from ai.search.astar import astar
from ai.search.bfs import bfs
from ai.search.dfs import dfs
from ai.search.ucs import ucs

MAZE_PATH = Path(__file__).parent.parent / "maze" / "maze_v2.txt"


def benchmark_planning(pairs_count: int = 100, seed: int = 42) -> None:
    maze = load_maze(MAZE_PATH)
    neighbors = make_ghost_neighbors(maze, released=True)
    heuristic = make_manhattan_heuristic(maze)

    candidates = [
        p for p in maze.walkable_positions()
        if not maze.is_house(p) and not maze.is_door(p)
    ]

    rng = random.Random(seed)
    pairs = [
        (rng.choice(candidates), rng.choice(candidates))
        for _ in range(pairs_count)
    ]

    algos = [
        ("Blinky (BFS)", lambda s, g: bfs(s, g, neighbors)),
        ("Pinky  (DFS)", lambda s, g: dfs(s, g, neighbors)),
        ("Inky   (UCS)", lambda s, g: ucs(s, g, neighbors)),
        ("Clyde  (A*) ", lambda s, g: astar(s, g, neighbors, heuristic)),
    ]

    print(f"Benchmarking search algorithms on {MAZE_PATH.name} ({pairs_count} pairs, seed={seed})...\n")

    results: dict[str, list[float]] = {name: [] for name, _ in algos}

    for start, goal in pairs:
        for name, fn in algos:
            t0 = time.perf_counter()
            _ = fn(start, goal)
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            results[name].append(elapsed_ms)

    print(f"{'Algorithm':<16} | {'Avg Time (ms)':<14} | {'Worst Time (ms)':<16} | {'Status':<10}")
    print("-" * 62)

    total_avg = 0.0
    for name, _ in algos:
        times = results[name]
        avg_ms = sum(times) / len(times)
        worst_ms = max(times)
        total_avg += avg_ms
        print(f"{name:<16} | {avg_ms:>12.3f} ms | {worst_ms:>14.3f} ms | {'OK':<10}")

    print("-" * 62)
    print(f"Total single-tick 4-ghost plan time (avg): {total_avg:.3f} ms (budget: <= 8.000 ms)")
    if total_avg <= 8.0:
        print("PASS: 4 ghosts together plan well within 8 ms in a single tick.")
    else:
        print("WARNING: Total time exceeds 8 ms budget.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Benchmark ghost planning timing")
    parser.add_argument("--pairs", type=int, default=100, help="Number of start/goal pairs")
    parser.add_argument("--seed", type=int, default=42, help="RNG seed")
    args = parser.parse_args()
    benchmark_planning(pairs_count=args.pairs, seed=args.seed)
