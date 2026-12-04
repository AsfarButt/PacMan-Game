"""Static, maze-derived Pac-Man junction checkpoints for path prediction."""

from __future__ import annotations
from collections import deque
import hashlib
import json
from pathlib import Path
from typing import Any

from engine.maze import Maze

_DIRECTIONS = (
    ("up", (-1, 0)),
    ("down", (1, 0)),
    ("left", (0, -1)),
    ("right", (0, 1)),
)


def normalized_maze_text(maze: Maze) -> str:
    """Return the parsed maze layout with normalized LF line endings."""
    return "\n".join(
        "".join(maze.tile((row, col)).char for col in range(maze.cols))
        for row in range(maze.rows)
    )


def maze_layout_sha1(maze: Maze) -> str:
    return hashlib.sha1(normalized_maze_text(maze).encode("ascii")).hexdigest()


def is_left_right_symmetric(maze: Maze) -> bool:
    return all(
        maze.tile((row, col)).char == maze.tile((row, maze.cols - 1 - col)).char
        for row in range(maze.rows)
        for col in range(maze.cols // 2)
    )


def _pacman_walkable(maze: Maze) -> set[tuple[int, int]]:
    # This includes mud (~), which Maze.is_pacman_walkable treats as floor.
    return {pos for pos in maze.all_positions() if maze.is_pacman_walkable(pos)}


def _junction_zones(
    maze: Maze,
    walkable: set[tuple[int, int]],
) -> list[set[tuple[int, int]]]:
    junctions = {
        pos for pos in walkable
        if len(maze.pacman_neighbors(pos)) >= 3
    }
    zones: list[set[tuple[int, int]]] = []
    remaining = set(junctions)
    while remaining:
        start = min(remaining)
        remaining.remove(start)
        zone = {start}
        queue = [start]
        while queue:
            row, col = queue.pop()
            for dr in (-1, 0, 1):
                for dc in (-1, 0, 1):
                    neighbor = (row + dr, col + dc)
                    if (dr or dc) and neighbor in remaining:
                        remaining.remove(neighbor)
                        zone.add(neighbor)
                        queue.append(neighbor)
        zones.append(zone)
    return zones


def _representative(zone: set[tuple[int, int]]) -> tuple[int, int]:
    row_mean = sum(row for row, _ in zone) / len(zone)
    col_mean = sum(col for _, col in zone) / len(zone)
    return min(
        zone,
        key=lambda pos: (
            (pos[0] - row_mean) ** 2 + (pos[1] - col_mean) ** 2,
            pos,
        ),
    )


def _zone_exits(
    zone: set[tuple[int, int]],
    walkable: set[tuple[int, int]],
) -> list[tuple[tuple[int, int], str, tuple[int, int]]]:
    exits = []
    for row, col in sorted(zone):
        for direction, (dr, dc) in _DIRECTIONS:
            outside = (row + dr, col + dc)
            if outside in walkable and outside not in zone:
                exits.append(((row, col), direction, outside))
    return exits


def _zone_rank(
    zone: set[tuple[int, int]],
    walkable: set[tuple[int, int]],
) -> tuple[int, int, tuple[int, int]]:
    # Count distinct boundary exits, then prefer larger junction clusters.
    return (-len(_zone_exits(zone, walkable)), -len(zone), _representative(zone))


def _chebyshev(a: tuple[int, int], b: tuple[int, int]) -> int:
    return max(abs(a[0] - b[0]), abs(a[1] - b[1]))


def _select_zones(
    zones: list[set[tuple[int, int]]],
    walkable: set[tuple[int, int]],
    spacing: int,
    mirror: bool,
    maze: Maze,
) -> list[tuple[set[tuple[int, int]], set[tuple[int, int]] | None]]:
    """Select spaced zones; a tuple's second zone is its left-right mirror."""
    if not mirror:
        kept: list[tuple[set[tuple[int, int]], set[tuple[int, int]] | None]] = []
        representatives: list[tuple[int, int]] = []
        for zone in sorted(zones, key=lambda z: _zone_rank(z, walkable)):
            center = _representative(zone)
            if all(_chebyshev(center, other) >= spacing for other in representatives):
                kept.append((zone, None))
                representatives.append(center)
        return kept

    by_tiles = {frozenset(zone): zone for zone in zones}
    remaining = set(by_tiles)
    units: list[tuple[set[tuple[int, int]], set[tuple[int, int]] | None]] = []
    while remaining:
        key = min(remaining, key=lambda items: min(items))
        zone = by_tiles[key]
        reflected_key = frozenset((row, maze.cols - 1 - col) for row, col in zone)
        reflected = by_tiles.get(reflected_key)
        if reflected is None:
            # Symmetric input must produce symmetric components; fail closed to
            # full generation if an unexpected tile-level asymmetry is found.
            return _select_zones(zones, walkable, spacing, False, maze)
        remaining.discard(key)
        remaining.discard(reflected_key)
        if reflected_key == key:
            units.append((zone, None))
        else:
            left, right = sorted((zone, reflected), key=lambda z: _representative(z)[1])
            units.append((left, right))

    units.sort(
        key=lambda pair: _zone_rank(pair[0], walkable)
    )
    kept_units = []
    representatives: list[tuple[int, int]] = []
    for left, right in units:
        candidate_reps = [_representative(left)]
        if right is not None:
            candidate_reps.append(_representative(right))
            # A pair too close across the center seam cannot be mirrored while
            # preserving the configured representative spacing.
            if _chebyshev(candidate_reps[0], candidate_reps[1]) < spacing:
                continue
        if all(
            _chebyshev(candidate, existing) >= spacing
            for candidate in candidate_reps
            for existing in representatives
        ):
            kept_units.append((left, right))
            representatives.extend(candidate_reps)
    return kept_units


def _nearest_checkpoint_exit(
    start: tuple[int, int],
    current_id: int,
    tile_to_id: dict[tuple[int, int], int],
    maze: Maze,
) -> tuple[int | None, int | None]:
    queue = deque([(start, 1)])
    seen = {start}
    while queue:
        pos, distance = queue.popleft()
        checkpoint_id = tile_to_id.get(pos)
        if checkpoint_id is not None and checkpoint_id != current_id:
            return checkpoint_id, distance
        for neighbor in maze.pacman_neighbors(pos):
            if neighbor not in seen:
                seen.add(neighbor)
                queue.append((neighbor, distance + 1))
    return None, None


def build_checkpoints(
    maze: Maze,
    min_spacing: int = 5,
    mirror: bool = True,
) -> dict[str, Any]:
    """Generate checkpoint clusters and their nearest checkpoint exits."""
    walkable = _pacman_walkable(maze)
    zones = _junction_zones(maze, walkable)
    mirror = mirror and is_left_right_symmetric(maze)
    units = _select_zones(zones, walkable, min_spacing, mirror, maze)

    entries: list[dict[str, Any]] = []
    for left, right in units:
        left_id = len(entries)
        left_center = _representative(left)
        entries.append({
            "id": left_id,
            "center": list(left_center),
            "zone_tiles": [list(pos) for pos in sorted(left)],
            "exits": [],
            "mirror_id": left_id if right is None and mirror else None,
        })
        if right is not None:
            right_id = len(entries)
            right_center = _representative(right)
            entries[-1]["mirror_id"] = right_id
            entries.append({
                "id": right_id,
                "center": list(right_center),
                "zone_tiles": [list(pos) for pos in sorted(right)],
                "exits": [],
                "mirror_id": left_id,
            })

    tile_to_id = {
        tuple(tile): entry["id"]
        for entry in entries
        for tile in entry["zone_tiles"]
    }
    for entry in entries:
        zone = {tuple(pos) for pos in entry["zone_tiles"]}
        exits = []
        for _, direction, outside in _zone_exits(zone, walkable):
            leads_to, distance = _nearest_checkpoint_exit(
                outside, entry["id"], tile_to_id, maze
            )
            exits.append({"dir": direction, "leads_to": leads_to, "distance": distance})
        entry["exits"] = exits

    return {
        "version": 1,
        "maze_hash": maze_layout_sha1(maze),
        "checkpoints": entries,
    }


class CheckpointIndex:
    """Checkpoint document plus an O(1) tile-to-zone lookup."""

    def __init__(self, document: dict[str, Any]) -> None:
        self.document = document
        self.checkpoints = document["checkpoints"]
        self.regenerated = False
        self.tile_to_checkpoint = {
            tuple(tile): entry["id"]
            for entry in self.checkpoints
            for tile in entry["zone_tiles"]
        }

    def at(self, tile: tuple[int, int]) -> int | None:
        return self.tile_to_checkpoint.get(tile)


def load_or_generate_checkpoints(
    maze: Maze,
    data_dir: str | Path,
    filename: str = "checkpoints.json",
    min_spacing: int = 5,
    mirror: bool = True,
) -> CheckpointIndex:
    path = Path(data_dir) / filename
    expected_hash = maze_layout_sha1(maze)
    if path.is_file():
        try:
            document = json.loads(path.read_text(encoding="utf-8"))
            if document.get("maze_hash") == expected_hash:
                return CheckpointIndex(document)
        except (OSError, json.JSONDecodeError, KeyError, TypeError):
            pass
    print(f"[checkpoints] missing, invalid, or maze changed; regenerating {path}")
    document = build_checkpoints(maze, min_spacing=min_spacing, mirror=mirror)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8")
    index = CheckpointIndex(document)
    index.regenerated = True
    return index
