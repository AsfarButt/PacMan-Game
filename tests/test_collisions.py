"""
tests/test_collisions.py – Tests for collision detection, life logic, win/lose.

Uses small hand-built mazes to place Pac-Man and ghosts in controlled positions.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from engine.config import GameConfig
from engine.game import Game
from engine.maze import load_maze
from engine.types import Direction, GameOver, GameWon, LifeLost, Status
from ai.stubs import StandStillBrain

MAZE_PATH = Path(__file__).parent.parent / "maze" / "maze.txt"


def make_game(config: GameConfig | None = None) -> Game:
    maze = load_maze(MAZE_PATH)
    if config is None:
        config = GameConfig(
            strict_brains=True,
            # Release all ghosts immediately so we can test collision
            release_ticks=[0, 0, 0, 0],
        )
    brains = {i: StandStillBrain() for i in range(4)}
    return Game(maze, config, brains)


def _teleport_pacman(game: Game, pos: tuple[int, int]) -> None:
    """Force Pac-Man to a specific position (test helper)."""
    game.state.pacman.pos = pos
    game.state.pacman.prev_pos = pos


def _teleport_ghost(game: Game, ghost_id: int, pos: tuple[int, int]) -> None:
    """Force a ghost to a specific position and mark it released (test helper)."""
    g = game.state.ghosts[ghost_id]
    g.pos = pos
    g.prev_pos = pos
    g.released = True


def test_same_tile_collision_loses_life():
    """A ghost on the same tile as Pac-Man should cost a life."""
    game = make_game()
    initial_lives = game.state.lives
    # Place Pac-Man and ghost 0 on the same tile (a walkable, non-house tile).
    pos = (1, 1)  # top-left open area
    _teleport_pacman(game, pos)
    _teleport_ghost(game, 0, pos)
    events = game.step(Direction.NONE)
    life_lost_events = [e for e in events if isinstance(e, LifeLost)]
    assert life_lost_events, "No LifeLost emitted on same-tile collision"
    assert game.state.lives == initial_lives - 1


def test_swap_collision_loses_life():
    """Pac-Man and ghost swapping tiles in one tick should cost a life.

    Swap detection: ghost.pos == pacman.prev_pos AND ghost.prev_pos == pacman.pos
    is checked AFTER movements.  We set up the pre-step state so that after
    step() records prev_pos at the START of the tick, and both entities stay
    put (StandStill brain, Pac-Man NONE), the swap condition is already
    visible from the PREVIOUS tick's movement.

    Simplest approach: set pos/prev_pos directly on the state so that the
    *start-of-tick* recording produces the swap condition immediately.

    After step() records prev_pos:
      pacman.prev_pos <- pacman.pos (= pos_b)
      ghost.prev_pos  <- ghost.pos  (= pos_a)
    Then neither Pac-Man nor the ghost moves (NONE / StandStill).
    Collision check after Pac-Man moves:
      ghost.pos (pos_a) == pacman.prev_pos (pos_b)? NO
    So we must set it up so the check catches it via PREVIOUS tick's data.

    The cleanest way: pre-load the positions so that *before* step() runs,
    the swap has already happened (the entities are at opposite ends of their
    swap, with prev_pos reflecting the swap).
    That is: pacman.pos = pos_b, pacman.prev_pos = pos_a,
             ghost.pos = pos_a,  ghost.prev_pos = pos_b.
    After step() records prev_pos at tick start:
      pacman.prev_pos = pos_b (new), ghost.prev_pos = pos_a (new)
    That LOSES the swap signal.

    Correct setup: we want the swap to be detected AFTER Pac-Man moves in
    this tick.  So we arrange for Pac-Man to move from pos_a to pos_b
    while the ghost's prev state shows it came from pos_b to pos_a.
    After step() records prev at start: pacman.prev=pos_a, ghost.prev=pos_b.
    Pac-Man moves RIGHT to pos_b. Ghost stays (StandStill) at pos_a.
    Swap check: ghost.pos(pos_a)==pacman.prev_pos(pos_a)? YES (same).
                ghost.prev_pos(pos_b)==pacman.pos(pos_b)? YES. -> SWAP!
    """
    maze = load_maze(MAZE_PATH)

    # Find two adjacent walkable tiles where Pac-Man can move right.
    pos_a, pos_b = None, None
    for pos in maze.walkable_positions():
        if maze.is_house(pos) or maze.is_door(pos):
            continue
        right_nb = (pos[0], pos[1] + 1)
        if maze.in_bounds(right_nb) and maze.is_pacman_walkable(right_nb):
            pos_a, pos_b = pos, right_nb
            break

    assert pos_a and pos_b, "Could not find adjacent walkable pair"

    # Use fresh game with StandStill brains and no auto-release.
    config = GameConfig(strict_brains=True, release_ticks=[9999, 9999, 9999, 9999])
    brains = {i: StandStillBrain() for i in range(4)}
    _ = Game(maze, config, brains)

    # Set up: Pac-Man at pos_a (prev also pos_a), ghost at pos_b (prev also pos_b).
    # After step records prev: pacman.prev=pos_a, ghost.prev=pos_b.
    # Pac-Man moves RIGHT to pos_b (direction RIGHT buffered).
    # Ghost stays at pos_b (StandStill) → same-tile collision fires.
    # Actually for a pure swap test we want ghost to come from pos_b to pos_a.
    # Set ghost.prev_pos = pos_b, ghost.pos = pos_a manually BEFORE step, so
    # when step() records prev, it overwrites to pos_a.  Then Pac-Man moves to pos_b.
    # Swap: ghost.pos(pos_a) == pacman.prev_pos(pos_a)? YES.
    #        ghost.prev_pos... but step() just overwrote it to pos_a.
    # This won't work after overwrite.
    #
    # Solution: use a custom brain that moves the ghost from pos_b to pos_a
    # in the SAME tick that Pac-Man moves from pos_a to pos_b.
    class SwapBrain:
        """Move ghost from pos_b to pos_a on first call."""
        name = "swap_test"
        def __init__(self):
            self._moved = False
        def next_tile(self, view, ghost_id):
            if not self._moved and view.ghost_positions[ghost_id] == pos_b:
                self._moved = True
                return pos_a
            return view.ghost_positions[ghost_id]

    swap_brain = SwapBrain()
    config2 = GameConfig(strict_brains=False, release_ticks=[0, 9999, 9999, 9999])
    brains2 = {0: swap_brain, 1: StandStillBrain(), 2: StandStillBrain(), 3: StandStillBrain()}
    game2 = Game(maze, config2, brains2)

    # Place Pac-Man at pos_a and ghost 0 at pos_b.
    game2.state.pacman.pos = pos_a
    game2.state.pacman.prev_pos = pos_a
    game2.state.pacman.direction = Direction.NONE
    game2.state.pacman.buffered_direction = Direction.NONE
    ghost = game2.state.ghosts[0]
    ghost.released = True
    ghost.pos = pos_b
    ghost.prev_pos = pos_b

    # Direction RIGHT: Pac-Man moves pos_a -> pos_b.
    # SwapBrain:       ghost moves pos_b -> pos_a.
    # Result: they swapped. Swap collision should fire.
    initial_lives = game2.state.lives
    events = game2.step(Direction.RIGHT)
    life_events = [e for e in events if isinstance(e, LifeLost)]
    assert life_events, "Swap collision not detected"
    assert game2.state.lives == initial_lives - 1


def test_life_loss_resets_positions_keeps_score():
    """After a life loss: positions reset, score and pellets preserved."""
    game = make_game()
    # Eat a pellet first by moving right from start.
    for _ in range(3):
        game.step(Direction.RIGHT)
    score_before = game.state.score
    pellets_before = len(game.state.pellets)
    pacman_start = load_maze(MAZE_PATH).pacman_start

    # Force a collision.
    _teleport_ghost(game, 0, game.state.pacman.pos)
    game.step(Direction.NONE)

    # Score and pellets preserved.
    assert game.state.score == score_before
    assert len(game.state.pellets) == pellets_before
    # Pac-Man reset to start.
    assert game.state.pacman.pos == pacman_start


def test_life_loss_release_timers_restart():
    """After a life loss, all ghosts become unreleased and timers restart."""
    game = make_game()
    # Force a collision to trigger life loss.
    _teleport_ghost(game, 0, game.state.pacman.pos)
    game.step(Direction.NONE)
    # All ghosts should be back in house, unreleased.
    for g in game.state.ghosts:
        assert g.released is False


def test_lives_zero_gives_lost_and_gameover():
    """Losing the last life should set status=LOST and emit GameOver."""
    game = make_game(GameConfig(lives=1, strict_brains=True, release_ticks=[0,0,0,0]))
    _teleport_ghost(game, 0, game.state.pacman.pos)
    events = game.step(Direction.NONE)
    game_over_events = [e for e in events if isinstance(e, GameOver)]
    assert game_over_events, "GameOver not emitted"
    assert game.state.status == Status.LOST


def test_step_after_game_over_does_nothing():
    """Calling step() after LOST should return [] and not change state."""
    game = make_game(GameConfig(lives=1, strict_brains=True, release_ticks=[0,0,0,0]))
    _teleport_ghost(game, 0, game.state.pacman.pos)
    game.step(Direction.NONE)
    assert game.state.status == Status.LOST
    score = game.state.score
    events = game.step(Direction.RIGHT)
    assert events == []
    assert game.state.score == score


def test_eating_last_pellet_gives_won():
    """Clearing all pellets should emit GameWon and set status=WON."""
    game = make_game(GameConfig(strict_brains=True, release_ticks=[9999,9999,9999,9999]))
    # Remove all pellets except one.
    maze = load_maze(MAZE_PATH)
    state = game.state
    pacman_pos = state.pacman.pos
    # Keep only one pellet adjacent to Pac-Man.
    nbs = maze.pacman_neighbors(pacman_pos)
    last_pellet = None
    for nb in nbs:
        if nb in state.pellets:
            last_pellet = nb
            break
    assert last_pellet, "No pellet adjacent to Pac-Man start"
    state.pellets = {last_pellet}
    # Move Pac-Man onto it.
    dr = last_pellet[0] - pacman_pos[0]
    dc = last_pellet[1] - pacman_pos[1]
    from engine.types import Direction
    dir_map = {(-1,0): Direction.UP, (1,0): Direction.DOWN, (0,-1): Direction.LEFT, (0,1): Direction.RIGHT}
    move_dir = dir_map[(dr, dc)]
    events = game.step(move_dir)
    won_events = [e for e in events if isinstance(e, GameWon)]
    assert won_events, "GameWon not emitted after eating last pellet"
    assert game.state.status == Status.WON
