from ai.registry import build_brains
from engine.checkpoints import CheckpointIndex, build_checkpoints
from engine.config import GameConfig
from engine.game import Game
from engine.maze import load_maze
from engine.markov import MarkovModel
from engine.types import Direction, TakeoverStart


def test_six_ghost_game_prediction_targets_and_takeover_exclusion():
    maze = load_maze("maze/maze.txt")
    config = GameConfig(release_ticks=[0, 80, 160, 240, 320, 400])
    index = CheckpointIndex(build_checkpoints(maze))
    game = Game(maze, config, build_brains(config), checkpoints=index, markov_model=MarkovModel(3))
    assert len(game.state.ghosts) == 6
    assert [ghost.is_interceptor for ghost in game.state.ghosts] == [False] * 4 + [True] * 2
    checkpoint = index.checkpoints[0]
    game.state.pacman.pos = tuple(checkpoint["center"])
    game.state.pacman.direction = Direction.RIGHT
    game._make_interceptor_predictions(game.state)
    for ghost_id in (4, 5):
        path = game.interceptor_paths[ghost_id]
        assert path[0] == game.state.pacman.pos
        assert all(maze.is_pacman_walkable(tile) for tile in path)
        assert game.interceptor_targets[ghost_id] == path[-1]
        assert game.target_for_ghost(ghost_id) in maze.all_positions()

    # Give interceptors artificially dominant scores: only original four may win.
    for ghost in game.state.ghosts:
        ghost.released = True
        ghost.efficiency_score = 1000 if ghost.is_interceptor else 0
        ghost.zone_counts = [ghost.efficiency_score, 0, 0]
    game.state.ghosts[0].efficiency_score = 50
    game.state.ghosts[0].zone_counts = [50, 0, 0]
    events = []
    game._evaluate_takeover(game.state, events)
    started = next(event for event in events if isinstance(event, TakeoverStart))
    assert started.victim_id < 4 and started.donor_id < 4
    learned_model = game.markov_model
    learned_model.observe(10, "left", "up")
    game.reset()
    assert game.markov_model is learned_model
    assert game.markov_model.first_order[(10, "left")]["up"] == 1


def test_checkpoint_entry_exit_learns_first_step_out():
    maze = load_maze("maze/maze.txt")
    tile = (2, 1)
    index = CheckpointIndex({
        "version": 1, "maze_hash": "",
        "checkpoints": [{"id": 7, "center": list(tile), "zone_tiles": [list(tile)]}],
    })
    config = GameConfig()
    game = Game(maze, config, build_brains(config), checkpoints=index, markov_model=MarkovModel(2))
    pacman = game.state.pacman
    pacman.prev_pos, pacman.pos = (2, 2), tile
    serial = game.retarget_serial
    game._track_pacman_checkpoint(game.state, moved=True)
    assert game._active_checkpoint == 7
    assert game.retarget_serial == serial + 1
    pacman.prev_pos, pacman.pos = tile, (1, 1)
    game._track_pacman_checkpoint(game.state, moved=True)
    assert game.markov_model.first_order[(7, "left")]["up"] == 1
    assert game.markov_model.second_order[(None, 7, "left")]["up"] == 1

