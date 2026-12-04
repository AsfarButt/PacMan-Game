"""
tests/test_power.py – Comprehensive tests for power pellets and frightened mode.
"""

from __future__ import annotations
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from ai.player import RandomPlayer
from ai.registry import build_brains, build_frightened_brains
from ai.stubs import StandStillBrain
from engine.config import GameConfig
from engine.game import Game
from engine.maze import load_maze
from engine.types import (
    Direction,
    FrightenedEnded,
    FrightenedStarted,
    GhostEaten,
    LifeLost,
    PowerPelletEaten,
    Status,
)

MAZE_PATH = Path(__file__).parent.parent / "maze" / "maze.txt"


def make_power_game(config: GameConfig | None = None) -> Game:
    maze = load_maze(MAZE_PATH)
    if config is None:
        config = GameConfig(strict_brains=False)
    brains = {i: StandStillBrain() for i in range(4)}
    frightened_brains = {i: StandStillBrain() for i in range(4)}
    return Game(maze, config, brains, frightened_brains=frightened_brains)


def test_eating_power_pellet_frightens_all_non_respawning_ghosts():
    """Eating 'o' frightens all non-respawning ghosts, including ones in house."""
    game = make_power_game()
    # Teleport Pac-Man next to power pellet at (1, 1)
    game.state.pacman.pos = (1, 2)
    game.state.pacman.move_from = (1, 2)
    game.state.pacman.next_move_tick = 0

    events = game.step(Direction.LEFT)  # steps onto (1, 1)
    assert any(isinstance(e, PowerPelletEaten) for e in events)
    assert any(isinstance(e, FrightenedStarted) for e in events)
    assert game.state.power_ticks_left in (game.config.power_duration_ticks, game.config.power_duration_ticks - 1)

    # All 4 ghosts should be frightened (even those in house)
    for g in game.state.ghosts:
        assert g.frightened is True, f"Ghost {g.id} was not frightened"


def test_power_timer_expires_and_clears_flag():
    """Timer counts down each tick; at 0, ghosts lose frightened and FrightenedEnded is emitted."""
    game = make_power_game()
    game.state.pacman.pos = (1, 2)
    game.state.pacman.next_move_tick = 0
    game.step(Direction.LEFT)  # eat (1, 1)

    assert game.state.power_ticks_left > 0
    duration = game.state.power_ticks_left

    all_events = []
    for _ in range(duration):
        evts = game.step(Direction.NONE)
        all_events.extend(evts)

    assert game.state.power_ticks_left == 0
    for g in game.state.ghosts:
        assert g.frightened is False
    assert any(isinstance(e, FrightenedEnded) for e in all_events)


def test_second_power_pellet_resets_timer_and_chain():
    """Eating a second power pellet resets power_ticks_left and ghosts_eaten_chain."""
    game = make_power_game()
    # Eat first power pellet
    game.state.pacman.pos = (1, 2)
    game.state.pacman.next_move_tick = 0
    game.step(Direction.LEFT)  # eats (1, 1)

    # Simulate eating a ghost so chain is > 0
    game.state.ghosts_eaten_chain = 2
    game.state.power_ticks_left = 50

    # Eat second power pellet at (1, 43)
    game.state.pacman.pos = (1, 42)
    game.state.pacman.next_move_tick = game.state.tick
    game.step(Direction.RIGHT)  # eats (1, 43)

    assert game.state.power_ticks_left in (game.config.power_duration_ticks, game.config.power_duration_ticks - 1)
    assert game.state.ghosts_eaten_chain == 0


def test_ghost_eat_scores_progression():
    """Eating ghosts scores 200, 400, 800, 1600, then caps at 1600."""
    game = make_power_game()
    # Activate power mode
    game.state.power_ticks_left = 200
    for g in game.state.ghosts:
        g.frightened = True
        g.released = True

    scores = []
    # Feed ghosts to Pac-Man sequentially
    for gid in range(4):
        ghost = game.state.ghosts[gid]
        ghost.pos = game.state.pacman.pos
        # Step to trigger collision
        evts = game.step(Direction.NONE)
        eaten_evts = [e for e in evts if isinstance(e, GhostEaten)]
        assert len(eaten_evts) == 1
        scores.append(eaten_evts[0].score)

    assert scores == [200, 400, 800, 1600]

    # Another ghost eaten while still in power mode (e.g. mock 5th ghost)
    ghost0 = game.state.ghosts[0]
    ghost0.frightened = True
    ghost0.pos = game.state.pacman.pos
    evts = game.step(Direction.NONE)
    eaten_evts = [e for e in evts if isinstance(e, GhostEaten)]
    assert eaten_evts[0].score == 1600


def test_eaten_ghost_returns_to_house_with_no_slide():
    """Eaten ghost returns to start tile with move_from == pos and waits respawn."""
    game = make_power_game()
    game.state.power_ticks_left = 200
    ghost = game.state.ghosts[0]
    ghost.frightened = True
    ghost.released = True
    ghost.pos = game.state.pacman.pos

    curr_tick = game.state.tick
    game.step(Direction.NONE)

    assert ghost.pos == game.maze.ghost_starts[0]
    assert ghost.move_from == game.maze.ghost_starts[0], "Ghost slide was not prevented!"
    assert ghost.released is False
    assert ghost.frightened is False
    assert ghost.release_tick == curr_tick + game.config.ghost_respawn_ticks
    assert ghost.next_move_tick == ghost.release_tick


def test_respawned_ghost_comes_out_normal_even_if_power_timer_running():
    """A ghost released again while power timer is running comes out normal."""
    config = GameConfig(ghost_respawn_ticks=2, power_duration_ticks=500)
    game = make_power_game(config)
    game.state.power_ticks_left = 500
    ghost = game.state.ghosts[0]
    ghost.frightened = True
    ghost.released = True
    ghost.pos = game.state.pacman.pos

    # Eat ghost
    game.step(Direction.NONE)
    assert ghost.released is False
    assert ghost.frightened is False

    # Advance until it is released again
    for _ in range(100):
        game.step(Direction.NONE)
        if ghost.released:
            break

    assert ghost.released is True
    # Must come out normal (not frightened)
    assert ghost.frightened is False


def test_non_frightened_ghost_takes_life_no_scared_ghost_eaten_same_tick():
    """Non-frightened ghost takes a life, and in same tick no frightened ghost is eaten."""
    game = make_power_game()
    game.state.power_ticks_left = 100
    # Ghost 0 is frightened, Ghost 1 is NOT frightened
    game.state.ghosts[0].frightened = True
    game.state.ghosts[0].released = True
    game.state.ghosts[0].pos = game.state.pacman.pos

    game.state.ghosts[1].frightened = False
    game.state.ghosts[1].released = True
    game.state.ghosts[1].pos = game.state.pacman.pos

    init_lives = game.state.lives
    events = game.step(Direction.NONE)

    # LifeLost must happen
    assert any(isinstance(e, LifeLost) for e in events)
    assert game.state.lives == init_lives - 1
    # No GhostEaten event should have been emitted
    assert not any(isinstance(e, GhostEaten) for e in events)


def test_ghosts_edible_false_makes_scared_ghosts_harmless():
    """When config.ghosts_edible=False, colliding with scared ghost does nothing."""
    config = GameConfig(ghosts_edible=False)
    game = make_power_game(config)
    game.state.power_ticks_left = 100
    ghost = game.state.ghosts[0]
    ghost.frightened = True
    ghost.released = True
    ghost.pos = game.state.pacman.pos

    init_lives = game.state.lives
    init_score = game.state.score
    events = game.step(Direction.NONE)

    assert not any(isinstance(e, LifeLost) for e in events)
    assert not any(isinstance(e, GhostEaten) for e in events)
    assert game.state.lives == init_lives
    assert game.state.score == init_score


def test_life_loss_clears_frightened_state():
    """Losing a life clears power timer and all frightened flags."""
    game = make_power_game()
    game.state.power_ticks_left = 150
    game.state.ghosts_eaten_chain = 2
    for g in game.state.ghosts:
        g.frightened = True

    # Cause collision with non-frightened ghost
    game.state.ghosts[0].frightened = False
    game.state.ghosts[0].pos = game.state.pacman.pos
    game.step(Direction.NONE)

    assert game.state.power_ticks_left == 0
    assert game.state.ghosts_eaten_chain == 0
    for g in game.state.ghosts:
        assert g.frightened is False


def test_swap_collision_works_for_scared_ghosts():
    """Swap collision (crossing through each other) eats the scared ghost."""
    game = make_power_game()
    game.state.power_ticks_left = 100
    ghost = game.state.ghosts[0]
    ghost.frightened = True
    ghost.released = True

    # Set up swap: Pac-Man moves (1, 10) -> (1, 11), Ghost moves (1, 11) -> (1, 10)
    pos_a = (1, 10)
    pos_b = (1, 11)

    game.state.pacman.pos = pos_b
    game.state.pacman.prev_pos = pos_a

    ghost.pos = pos_a
    ghost.prev_pos = pos_b

    # Directly test full collision check
    events: list = []
    res = game._check_collision_full(game.state, events)
    assert res is None
    assert any(isinstance(e, GhostEaten) for e in events)


def test_win_requires_power_pellets_too():
    """Player only wins when ALL pellets including power pellets are eaten."""
    game = make_power_game()
    # Leave ONLY the 4 power pellets
    game.state.pellets = set(game.maze.power_pellets)
    game.step(Direction.NONE)
    assert game.state.status == Status.RUNNING

    # Eat 3 of them
    pts = list(game.maze.power_pellets)
    game.state.pellets = {pts[0]}
    game.step(Direction.NONE)
    assert game.state.status == Status.RUNNING

    # Eat the last one
    game.state.pellets.clear()
    game.step(Direction.NONE)
    assert game.state.status == Status.WON


def test_determinism_with_power_pellets():
    """Determinism check: same seed and inputs produce identical states with power pellets."""
    def run_sim(seed: int) -> list[dict]:
        config = GameConfig(seed=seed)
        brains = build_brains(config, seed=seed)
        frightened_brains = build_frightened_brains(config, seed=seed)
        maze = load_maze(MAZE_PATH)
        game = Game(maze, config, brains, seed=seed, frightened_brains=frightened_brains)
        player = RandomPlayer(seed=seed)

        snapshots = []
        for _ in range(500):
            if game.state.status != Status.RUNNING:
                break
            d = player.act(game.view())
            game.step(d)
            snapshots.append(game.state.to_dict())
        return snapshots

    run1 = run_sim(42)
    run2 = run_sim(42)
    assert run1 == run2, "Determinism failed with power pellets in play!"
