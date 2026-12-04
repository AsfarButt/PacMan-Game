"""Tests for weighted-zone ghost evolution and permanent strategy transfers."""

from pathlib import Path

from ai.registry import build_brains
from engine.config import GameConfig
from engine.game import Game
from engine.maze import load_maze
from engine.types import TakeoverSkipped, TakeoverStart

MAZE_PATH = Path(__file__).parent.parent / "maze" / "maze.txt"


def make_test_game(seed: int = 42) -> Game:
    maze = load_maze(MAZE_PATH)
    config = GameConfig(
        seed=seed,
        EVOLUTION_INTERVAL=5.0,
        FLICKER_DURATION=1.0,
        release_ticks=[0, 0, 0, 0],
    )
    return Game(maze, config, build_brains(config, seed=seed), seed=seed)


def prepare_histories(game: Game, histories: list[list[int]]) -> None:
    for ghost, counts in zip(game.state.ghosts, histories):
        ghost.released = True
        ghost.zone_counts = list(counts)
        ghost.efficiency_score = sum(c * w for c, w in zip(counts, game.config.ZONE_WEIGHTS))


def test_weighted_score_selects_best_and_worst_then_transfers_permanently():
    game = make_test_game()
    prepare_histories(game, [[4, 8, 16], [1, 1, 1], [2, 5, 5], [3, 4, 5]])
    victim, donor = game.state.ghosts[1], game.state.ghosts[0]
    victim_pos = victim.pos
    old_brain = game.brains[victim.id]
    events = []

    game._evaluate_takeover(game.state, events)

    assert isinstance(events[0], TakeoverStart)
    assert events[0].victim_id == victim.id
    assert events[0].donor_id == donor.id
    assert game.brains[victim.id] is not old_brain
    assert game.brains[victim.id] is not game.brains[donor.id]
    assert game.brains[victim.id].name == game.brains[donor.id].name == "bfs"
    assert victim.pos == victim_pos
    assert victim.speed_multiplier == 0.9
    assert victim.takeover_ticks_left == game.config.seconds_to_ticks(1.0)
    assert all(g.zone_counts == [0, 0, 0] and g.efficiency_score == 0 for g in game.state.ghosts)

    game._end_takeover("expired", [])
    assert game.state.takeover_victim_id is None
    assert game.brains[victim.id].name == "bfs"
    assert victim.evolution_source == donor.name


def test_zone_counts_break_equal_weighted_scores_in_zone_order():
    game = make_test_game()
    # Blinky and Pinky both score 6; zone 2 breaks the tie in Blinky's favor.
    prepare_histories(game, [[0, 2, 2], [0, 0, 6], [1, 0, 0], [0, 1, 0]])
    events = []
    game._evaluate_takeover(game.state, events)
    assert isinstance(events[0], TakeoverStart)
    assert events[0].donor_id == 0
    assert events[0].victim_id == 3


def test_identical_zone_histories_skip_and_scores_reset():
    game = make_test_game()
    prepare_histories(game, [[2, 4, 8]] * 4)
    events = []
    game._evaluate_takeover(game.state, events)
    assert isinstance(events[0], TakeoverSkipped)
    assert "tied" in events[0].reason
    assert all(g.zone_counts == [0, 0, 0] and g.efficiency_score == 0 for g in game.state.ghosts)


def test_inactive_ghosts_are_excluded_from_ranking():
    game = make_test_game()
    prepare_histories(game, [[8, 0, 0], [0, 0, 0], [100, 100, 100], [200, 200, 200]])
    game.state.ghosts[2].frightened = True
    game.state.ghosts[3].respawning = True
    events = []
    game._evaluate_takeover(game.state, events)
    assert isinstance(events[0], TakeoverStart)
    assert events[0].donor_id == 0
    assert events[0].victim_id == 1


def test_seeded_random_choice_breaks_complete_ranking_ties():
    results = []
    for _ in range(2):
        game = make_test_game(seed=7)
        prepare_histories(game, [[10, 0, 0], [0, 0, 0], [0, 0, 0], [10, 0, 0]])
        events = []
        game._evaluate_takeover(game.state, events)
        results.append((events[0].victim_id, events[0].donor_id))
    assert results[0] == results[1]
