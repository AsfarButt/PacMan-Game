"""Tests for attack-entry based automatic difficulty scaling."""

from pathlib import Path

from ai.stubs import StandStillBrain
from engine.config import GameConfig
from engine.game import Game
from engine.maze import load_maze, parse_maze
from engine.types import DifficultyChanged, GhostSpeedCapped

MAZE_PATH = Path(__file__).parent.parent / "maze" / "maze.txt"


def make_game(**config_overrides) -> Game:
    """Build a small game with stationary ghosts for difficulty tests."""
    maze = parse_maze("#########\n#P.G...G#\n#########")
    config = GameConfig(release_ticks=[0, 9999, 9999, 9999], **config_overrides)
    return Game(maze, config, {i: StandStillBrain() for i in range(4)})


def test_attack_entries_are_counted_once_and_ignore_frightened_ghosts():
    game = make_game()
    ghost = game.state.ghosts[0]
    ghost.released = True
    ghost.pos = (1, 3)

    game._update_zone_metrics(game.state, [])
    game._update_zone_metrics(game.state, [])
    assert ghost.attack_entry_events == 1
    assert game.state.difficulty_interval_entries == 1

    ghost.pos = (1, 7)
    game._update_zone_metrics(game.state, [])
    ghost.pos = (1, 3)
    game._update_zone_metrics(game.state, [])
    assert ghost.attack_entry_events == 2
    assert game.state.difficulty_interval_entries == 2

    ghost.pos = (1, 7)
    game._update_zone_metrics(game.state, [])
    ghost.pos = (1, 3)
    ghost.frightened = True
    game._update_zone_metrics(game.state, [])
    assert game.state.difficulty_interval_entries == 2


def test_monitor_checks_once_per_interval_and_increases_above_threshold():
    game = make_game(DIFFICULTY_CHECK_INTERVAL=2 / 32, ATTACK_EVENT_THRESHOLD=1)
    game.state.difficulty_interval_entries = 2
    events = []

    game._update_auto_difficulty(game.state, events)
    assert game.state.difficulty_level == 0
    assert game.state.difficulty_interval_entries == 2

    game._update_auto_difficulty(game.state, events)
    assert game.state.difficulty_level == 1
    assert game.state.difficulty_window_ticks == 0
    assert game.state.difficulty_interval_entries == 0
    assert isinstance(events[0], DifficultyChanged)
    assert events[0].direction == "increased"


def test_at_or_below_threshold_does_not_change_difficulty_and_resets_window():
    game = make_game(DIFFICULTY_CHECK_INTERVAL=1 / 32, ATTACK_EVENT_THRESHOLD=8)
    game.state.difficulty_interval_entries = 8
    game.state.ghosts[0].attack_entry_events = 13
    events = []

    game._update_auto_difficulty(game.state, events)

    assert game.state.difficulty_level == 0
    assert game.state.difficulty_window_ticks == 0
    assert game.state.difficulty_interval_entries == 0
    assert game.state.ghosts[0].attack_entry_events == 13
    assert not events


def test_speed_increment_respects_takeover_multiplier_and_pacman_cap():
    game = make_game()
    ghost = game.state.ghosts[0]
    ghost.speed_multiplier = 0.9
    assert game._rate_at_difficulty(game.state, ghost, 10) == 93
    assert game._rate_at_difficulty(game.state, ghost, 100) == 100

    game.state.pacman.last_move_period = 2
    game.state.pacman.last_move_tick = 0
    assert game._pacman_speed_rate(game.state) == 200
    assert game._rate_at_difficulty(game.state, ghost, 100) == 200


def test_speed_cap_ratio_is_clamped_and_interceptors_can_be_excluded():
    game = make_game(DIFFICULTY_MAX_SPEED_RATIO=1.5, DIFFICULTY_AFFECTS_INTERCEPTORS=False)
    ghost = game.state.ghosts[0]
    ghost.is_interceptor = True

    assert game._ghost_speed_cap_rate(game.state) == game._pacman_speed_rate(game.state)
    assert game._rate_at_difficulty(game.state, ghost, 20) == 70


def test_zero_speed_cap_does_not_divide_by_zero():
    game = make_game(DIFFICULTY_MAX_SPEED_RATIO=0)
    ghost = game.state.ghosts[0]
    ghost.released = True

    game._move_ghosts(game.state, [])

    assert game._ghost_speed_rate(game.state, ghost) == 0


def test_frightened_speed_keeps_existing_rate_and_cap_alert_is_once():
    game = make_game(ghost_speed_percent=100)
    ghost = game.state.ghosts[0]
    ghost.released = True
    ghost.frightened = True
    assert game._ghost_speed_rate(game.state, ghost) == 50

    ghost.frightened = False
    events = []
    game._move_ghosts(game.state, events)
    game._move_ghosts(game.state, events)
    capped = [event for event in events if isinstance(event, GhostSpeedCapped)]
    assert len(capped) == 1
    assert capped[0].ghost_name == ghost.name


def test_power_pellet_does_not_clear_interval_monitoring():
    game = Game(load_maze(MAZE_PATH), GameConfig(), {i: StandStillBrain() for i in range(4)})
    game.state.difficulty_window_ticks = 321
    game.state.difficulty_interval_entries = 5
    game.state.ghosts[0].attack_entry_events = 5
    power_tile = next(iter(game.state.power_pellets))

    game._eat_pellet(game.state, power_tile, [])

    assert game.state.difficulty_window_ticks == 321
    assert game.state.difficulty_interval_entries == 5
    assert game.state.ghosts[0].attack_entry_events == 5


def test_restart_and_game_over_reset_difficulty_monitor_and_level():
    game = make_game()
    game.state.difficulty_interval_entries = 5
    game.state.difficulty_window_ticks = 17
    game.state.difficulty_level = 3
    game.reset()

    assert game.state.difficulty_window_ticks == 0
    assert game.state.difficulty_interval_entries == 0
    assert game.state.difficulty_level == 0

    ghost = game.state.ghosts[0]
    game.state.lives = 1
    ghost.released = True
    ghost.pos = game.state.pacman.pos
    game.state.difficulty_window_ticks = 12
    game.state.difficulty_interval_entries = 4
    game.state.difficulty_level = 2
    game._handle_life_lost(game.state)

    assert game.state.difficulty_window_ticks == 0
    assert game.state.difficulty_interval_entries == 0
    assert game.state.difficulty_level == 0


def test_level_change_resets_interval_but_keeps_level_by_default():
    game = make_game()
    game.state.difficulty_level = 3
    game.state.difficulty_window_ticks = 12
    game.state.difficulty_interval_entries = 4

    game.on_level_change()

    assert game.state.difficulty_level == 3
    assert game.state.difficulty_window_ticks == 0
    assert game.state.difficulty_interval_entries == 0


def test_level_change_can_reset_level_when_configured():
    game = make_game(DIFFICULTY_RESET_ON_LEVEL_CHANGE=True)
    game.state.difficulty_level = 3

    game.on_level_change()

    assert game.state.difficulty_level == 0
