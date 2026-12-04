"""tools/search_demo.py – Compares BFS, DFS, UCS, and A* on the real maze.

Usage:
    python tools/search_demo.py [--pairs N] [--seed N] [--mud FLOAT]

Example:
    python tools/search_demo.py --pairs 200 --seed 42
    python tools/search_demo.py --pairs 200 --seed 42 --mud 0.05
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

DEFAULT_MAZE_PATH = Path(__file__).parent.parent / "maze" / "maze_v2.txt"


def run_demo(maze_file: Path | None = None, pairs_count: int = 200, seed: int = 42, mud_ratio: float = 0.0) -> None:
    target_maze = maze_file or DEFAULT_MAZE_PATH
    maze = load_maze(target_maze)

    if mud_ratio > 0.0:
        rng_mud = random.Random(seed)
        pellets = list(maze.initial_pellets)
        k = int(len(pellets) * mud_ratio)
        mud_tiles = set(rng_mud.sample(pellets, k))
        maze = maze.clone_with_mud(mud_tiles)
        print(f"Added mud to {k} tiles ({mud_ratio*100:.1f}%).")

    candidates = [
        p for p in maze.walkable_positions()
        if not maze.is_house(p) and not maze.is_door(p)
    ]

    rng = random.Random(seed)
    pairs = [
        (rng.choice(candidates), rng.choice(candidates))
        for _ in range(pairs_count)
    ]

    neighbors = make_ghost_neighbors(maze, released=True)
    heuristic = make_manhattan_heuristic(maze)

    algos = [
        ("BFS", lambda s, g: bfs(s, g, neighbors)),
        ("DFS", lambda s, g: dfs(s, g, neighbors)),
        ("UCS", lambda s, g: ucs(s, g, neighbors)),
        ("A*",  lambda s, g: astar(s, g, neighbors, heuristic)),
    ]

    # Metrics storage
    stats: dict[str, dict[str, float]] = {
        name: {"steps": 0.0, "cost": 0.0, "nodes": 0.0, "ms": 0.0}
        for name, _ in algos
    }

    differing_pairs: list[dict] = []

    print(f"Running comparison over {pairs_count} random pairs (seed={seed})...\n")

    for start, goal in pairs:
        pair_results = {}
        for name, fn in algos:
            t0 = time.perf_counter()
            res = fn(start, goal)
            ms = (time.perf_counter() - t0) * 1000.0

            steps = max(0, len(res.path) - 1)
            cost = res.cost if res.cost is not None else 0
            expanded = res.expanded
            stats[name]["steps"] += steps
            stats[name]["cost"] += cost
            stats[name]["nodes"] += expanded
            stats[name]["ms"] += ms
            pair_results[name] = {"steps": steps, "cost": cost, "path": res.path}

        # Check if BFS, UCS, and A* differ (e.g. mud detour or steps/costs differ)
        b_res = pair_results["BFS"]
        u_res = pair_results["UCS"]
        a_res = pair_results["A*"]
        if b_res["cost"] != u_res["cost"] or b_res["steps"] != u_res["steps"] or b_res["path"] != u_res["path"]:
            if len(differing_pairs) < 5:
                differing_pairs.append({
                    "start": start,
                    "goal": goal,
                    "BFS": b_res,
                    "UCS": u_res,
                    "A*": a_res,
                })

    # Header
    print(f"{'Algorithm':<10} | {'Avg Steps':<11} | {'Avg Cost':<10} | {'Avg Nodes Exp':<14} | {'Avg Time (ms)':<14}")
    print("-" * 72)
    for name, _ in algos:
        avg_steps = stats[name]["steps"] / pairs_count
        avg_cost  = stats[name]["cost"] / pairs_count
        avg_nodes = stats[name]["nodes"] / pairs_count
        avg_ms    = stats[name]["ms"] / pairs_count
        print(f"{name:<10} | {avg_steps:<11.2f} | {avg_cost:<10.2f} | {avg_nodes:<14.2f} | {avg_ms:<14.3f}")

    if differing_pairs:
        print("\n--- Example pairs where BFS and UCS/A* differ ---")
        for idx, dp in enumerate(differing_pairs, 1):
            print(f"Pair {idx}: Start={dp['start']} -> Goal={dp['goal']}")
            print(f"  BFS: steps={dp['BFS']['steps']}, cost={dp['BFS']['cost']}")
            print(f"  UCS: steps={dp['UCS']['steps']}, cost={dp['UCS']['cost']}")
            print(f"  A* : steps={dp['A*']['steps']}, cost={dp['A*']['cost']}")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="Pac-Man Search Algorithms Benchmark")
    p.add_argument("--maze",  type=str, default=None, help="Path to maze file")
    p.add_argument("--pairs", type=int, default=200, help="Number of start/goal pairs")
    p.add_argument("--seed",  type=int, default=42,  help="RNG seed")
    p.add_argument("--mud",   type=float, default=0.0, help="Fraction of pellets to turn into mud")
    args = p.parse_args()
    maze_path = Path(args.maze) if args.maze else None
    run_demo(maze_file=maze_path, pairs_count=args.pairs, seed=args.seed, mud_ratio=args.mud)
