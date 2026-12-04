from engine.checkpoints import (
    CheckpointIndex, build_checkpoints, is_left_right_symmetric,
    load_or_generate_checkpoints, maze_layout_sha1,
)
from engine.maze import load_maze


def test_generated_checkpoints_are_symmetric_spaced_and_indexed():
    maze = load_maze("maze/maze.txt")
    document = build_checkpoints(maze, min_spacing=5, mirror=True)
    checkpoints = document["checkpoints"]
    centers = [tuple(item["center"]) for item in checkpoints]
    assert is_left_right_symmetric(maze)
    assert 30 <= len(checkpoints) <= 45  # Current strict spacing yields 36.
    assert all(item["mirror_id"] is not None for item in checkpoints)
    assert all(
        max(abs(a[0] - b[0]), abs(a[1] - b[1])) >= 5
        for index, a in enumerate(centers) for b in centers[index + 1:]
    )
    index = CheckpointIndex(document)
    for item in checkpoints:
        assert index.at(tuple(item["center"])) == item["id"]
    assert document["maze_hash"] == maze_layout_sha1(maze)
    for item in checkpoints:
        assert all(len(maze.pacman_neighbors(tuple(tile))) >= 3 for tile in item["zone_tiles"])
        mirror = checkpoints[item["mirror_id"]]
        assert mirror["mirror_id"] == item["id"]


def test_checkpoint_hash_mismatch_regenerates_file(tmp_path):
    maze = load_maze("maze/maze.txt")
    path = tmp_path / "checkpoints.json"
    path.write_text('{"version": 1, "maze_hash": "stale", "checkpoints": []}', encoding="utf-8")
    index = load_or_generate_checkpoints(maze, tmp_path)
    assert index.regenerated is True
    assert index.document["maze_hash"] == maze_layout_sha1(maze)

