"""Per-tick nested attack-zone and weighted-score metrics."""

from engine.config import GameConfig
from engine.game import Game
from engine.maze import parse_maze
from engine.metrics import chebyshev
from engine.types import ZoneEntered
from ai.stubs import StandStillBrain


def make_corridor_game() -> Game:
    maze = parse_maze("#########\n#P.....G#\n#########")
    config = GameConfig(release_ticks=[0, 9999, 9999, 9999])
    brains = {i: StandStillBrain() for i in range(4)}
    return Game(maze, config, brains)


def test_square_zones_include_the_expected_nested_ranges():
    game = make_corridor_game()
    ghost = game.state.ghosts[0]
    ghost.released = True

    for distance, expected in ((4, [1, 1, 1]), (8, [0, 1, 1]), (13, [0, 0, 1])):
        ghost.zone_counts = [0, 0, 0]
        ghost.zone1_alerted = False
        ghost.efficiency_score = 0
        ghost.pos = (1, 1 + distance)
        game._update_zone_metrics(game.state, [])
        assert ghost.zone_counts == expected
        assert ghost.efficiency_score == sum(c * w for c, w in zip(expected, [3, 2, 1]))


def test_zones_use_chebyshev_distance_and_count_each_active_tick():
    game = make_corridor_game()
    ghost = game.state.ghosts[0]
    ghost.released = True
    ghost.pos = (5, 5)
    game.state.pacman.pos = (1, 1)
    assert chebyshev(ghost.pos, game.state.pacman.pos) == 4

    events = []
    for _ in range(3):
        game._update_zone_metrics(game.state, events)
    assert ghost.zone_counts == [3, 3, 3]
    assert ghost.efficiency_score == 18
    assert len([e for e in events if isinstance(e, ZoneEntered)]) == 1


def test_frightened_eaten_and_pen_ghosts_are_not_counted():
    game = make_corridor_game()
    ghost = game.state.ghosts[0]
    ghost.pos = (1, 2)
    for mode in ("pen", "frightened", "respawning"):
        ghost.released = mode != "pen"
        ghost.frightened = mode == "frightened"
        ghost.respawning = mode == "respawning"
        game._update_zone_metrics(game.state, [])
        assert ghost.zone_counts == [0, 0, 0]
        assert ghost.efficiency_score == 0


def test_cycle_reset_clears_zone_counts_scores_and_zone_one_alert_guard():
    game = make_corridor_game()
    ghost = game.state.ghosts[0]
    ghost.zone_counts = [4, 8, 12]
    ghost.efficiency_score = 40
    ghost.zone1_alerted = True
    game._reset_window_stats(game.state)
    assert ghost.zone_counts == [0, 0, 0]
    assert ghost.efficiency_score == 0
    assert not ghost.zone1_alerted
