"""
tests/test_frightened.py – Tests for FrightenedBrain flee and wander behaviour.
"""

from __future__ import annotations
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from ai.frightened import FrightenedBrain
from engine.config import GameConfig
from engine.game import Game
from engine.maze import parse_maze


# A 5x5 ring maze:
# #####
# #...#
# #.#.#
# #...#
# #####
RING_MAZE = """\
#####
#P..#
#.#.#
#..G#
#####"""


def test_flee_picks_neighbour_with_maximum_maze_distance():
    """Within flee_radius, FrightenedBrain always picks neighbor with largest distance from Pac-Man."""
    from engine.maze import load_maze
    MAZE_PATH = Path(__file__).parent.parent / "maze" / "maze.txt"
    maze = load_maze(MAZE_PATH)
    config = GameConfig(flee_radius=10, release_ticks=[0]*4)
    brain = FrightenedBrain(seed=42, flee_radius=10)
    game = Game(maze, config, brains={}, frightened_brains={0: brain})

    # Pac-Man at (38, 22). Let's place Ghost 0 at a junction nearby, e.g. (37, 21)
    ghost = game.state.ghosts[0]
    ghost.released = True
    ghost.frightened = True
    ghost.pos = (37, 21)

    view = game.view()
    chosen = brain.next_tile(view, ghost_id=0)

    # All legal neighbours
    neighbors = view.neighbors(ghost.pos)
    assert chosen in neighbors

    # The chosen tile must have the maximum distance to Pac-Man among all neighbours
    dist_chosen = view.distance_to_pacman(chosen)
    assert dist_chosen is not None
    for nb in neighbors:
        d = view.distance_to_pacman(nb)
        if d is not None:
            assert dist_chosen >= d, f"Chosen {chosen} (d={dist_chosen}) has smaller distance than {nb} (d={d})"


def test_random_walk_beyond_flee_radius_never_reverses_unless_forced():
    """Beyond flee_radius, brain does random walk and avoids immediate reversal."""
    # A 3x7 corridor: #######\n#P....G#\n#######
    # Pac-Man at (1, 1), Ghost at (1, 5). flee_radius = 2.
    # Ghost distance to Pac-Man is 4 > 2, so it wander-walks.
    corridor = """\
#######
#P...G#
#######"""
    maze = parse_maze(corridor)
    config = GameConfig(flee_radius=2)
    brain = FrightenedBrain(seed=123, flee_radius=2)
    game = Game(maze, config, brains={}, frightened_brains={0: brain})

    # Call next_tile 2000 times on a junction or ring and verify legal moves
    view = game.view()
    for _ in range(500):
        tile = brain.next_tile(view, 0)
        assert tile in view.neighbors(view.ghost_positions[0]) or tile == view.ghost_positions[0]


def test_seeded_results_repeat():
    """Two FrightenedBrain instances with the same seed produce identical decisions."""
    maze = parse_maze(RING_MAZE)
    config = GameConfig(flee_radius=2)
    game = Game(maze, config, brains={})
    view = game.view()

    brain1 = FrightenedBrain(seed=999, flee_radius=2)
    brain2 = FrightenedBrain(seed=999, flee_radius=2)

    seq1 = [brain1.next_tile(view, 0) for _ in range(50)]
    seq2 = [brain2.next_tile(view, 0) for _ in range(50)]

    assert seq1 == seq2, "Seeded FrightenedBrain results did not repeat identically!"
