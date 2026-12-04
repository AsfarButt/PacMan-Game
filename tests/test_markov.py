from engine.markov import MarkovModel, project_path
from engine.checkpoints import CheckpointIndex
from engine.maze import load_maze


def test_markov_counts_order_fallback_ties_and_direction_legality():
    model = MarkovModel(seed=4)
    model.observe(7, "up", "left", 3)
    model.observe(7, "up", "left", 3)
    assert model.first_order[(7, "up")]["left"] == 2
    assert model.second_order[(3, 7, "up")]["left"] == 2
    assert model.predict_first(7, "up", ["left", "down"], "up") == "left"
    assert model.predict_second(99, 7, "up", ["left", "down"], "up") == "left"
    assert model.predict_first(7, "up", ["up", "down"], "up") is None
    assert model.fallback_direction(["up", "down"], "up", None, "up") == "up"
    assert model.fallback_direction(["up", "down"], "left", "down", "up") == "up"

    tied_results = set()
    for seed in range(20):
        tied = MarkovModel(seed=seed)
        tied.observe(1, "left", "up")
        tied.observe(1, "left", "right")
        tied_results.add(tied.predict_first(1, "left", ["up", "right"]))
    assert tied_results == {"up", "right"}


def test_projection_is_legal_and_uses_requested_model_order():
    maze = load_maze("maze/maze.txt")
    model = MarkovModel(seed=1)
    model.first_order[(9, "right")] = {"down": 3}
    model.second_order[(2, 9, "right")] = {"left": 4}
    assert model.predict(1, 9, "right", ["down", "left"]) == "down"
    assert model.predict(2, 9, "right", ["down", "left"], previous_checkpoint=2) == "left"
    index = CheckpointIndex({"version": 1, "maze_hash": "", "checkpoints": []})
    path = project_path(maze.pacman_start, "right", maze, index, model, 1, horizon=7)
    assert len(path) == 8
    assert all(maze.is_pacman_walkable(tile) for tile in path)
    assert all(abs(a[0] - b[0]) + abs(a[1] - b[1]) == 1 for a, b in zip(path, path[1:]))

    start = (2, 1)
    checkpoint_index = CheckpointIndex({
        "version": 1, "maze_hash": "",
        "checkpoints": [{"id": 7, "center": list(start), "zone_tiles": [list(start)]}],
    })
    model.first_order[(7, "right")] = {"up": 1}
    model.second_order[(3, 7, "right")] = {"down": 1}
    first = project_path(start, "right", maze, checkpoint_index, model, 1, 1, previous_checkpoint=3)
    second = project_path(start, "right", maze, checkpoint_index, model, 2, 1, previous_checkpoint=3)
    assert first[1] == (1, 1)
    assert second[1] == (3, 1)

