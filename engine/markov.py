"""Checkpoint-based Markov learning and short-horizon path prediction."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
import random
from typing import Iterable

from engine.checkpoints import CheckpointIndex
from engine.maze import Maze

DirectionName = str
Tile = tuple[int, int]
_DELTAS: dict[DirectionName, Tile] = {
    "up": (-1, 0), "down": (1, 0), "left": (0, -1), "right": (0, 1),
}
_OPPOSITE = {"up": "down", "down": "up", "left": "right", "right": "left"}


@dataclass(frozen=True)
class PredictionInfo:
    """Confidence metadata captured from the same choice that built the path."""

    direction: DirectionName
    probability: float
    fallback: bool


class MarkovModel:
    """First and second order direction counts, with deterministic injection of RNG."""

    def __init__(self, seed: int | None = None) -> None:
        self.first_order: dict[tuple[int, DirectionName], dict[DirectionName, float]] = defaultdict(dict)
        self.second_order: dict[tuple[int | None, int, DirectionName], dict[DirectionName, float]] = defaultdict(dict)
        self.rng = random.Random(seed)
        self.revision = 0

    def observe(
        self, checkpoint: int, arrival: DirectionName, chosen: DirectionName,
        previous_checkpoint: int | None = None,
    ) -> None:
        first = self.first_order[(checkpoint, arrival)]
        first[chosen] = first.get(chosen, 0.0) + 1.0
        second = self.second_order[(previous_checkpoint, checkpoint, arrival)]
        second[chosen] = second.get(chosen, 0.0) + 1.0
        self.revision += 1

    def _choose(
        self, counts: dict[DirectionName, float] | None,
        legal: Iterable[DirectionName], previous: DirectionName | None,
    ) -> DirectionName | None:
        legal_set = set(legal)
        if not legal_set:
            return None
        candidates = legal_set - {_OPPOSITE[previous]} if previous in _OPPOSITE and len(legal_set) > 1 else legal_set
        if not candidates:
            candidates = legal_set
        available = {direction: count for direction, count in (counts or {}).items() if direction in candidates}
        if not available:
            return None
        best = max(available.values())
        return self.rng.choice(sorted(direction for direction, count in available.items() if count == best))

    def predict_first(
        self, checkpoint: int, arrival: DirectionName, legal: Iterable[DirectionName],
        previous: DirectionName | None = None,
    ) -> DirectionName | None:
        return self._choose(self.first_order.get((checkpoint, arrival)), legal, previous)

    def predict_second(
        self, previous_checkpoint: int | None, checkpoint: int, arrival: DirectionName,
        legal: Iterable[DirectionName], previous: DirectionName | None = None,
    ) -> DirectionName | None:
        result = self._choose(
            self.second_order.get((previous_checkpoint, checkpoint, arrival)), legal, previous
        )
        if result is None:
            result = self.predict_first(checkpoint, arrival, legal, previous)
        return result

    def predict(
        self, order: int, checkpoint: int, arrival: DirectionName,
        legal: Iterable[DirectionName], previous: DirectionName | None = None,
        previous_checkpoint: int | None = None,
    ) -> DirectionName | None:
        if order == 2:
            return self.predict_second(previous_checkpoint, checkpoint, arrival, legal, previous)
        return self.predict_first(checkpoint, arrival, legal, previous)

    def predict_with_confidence(
        self, order: int, checkpoint: int, arrival: DirectionName,
        legal: Iterable[DirectionName], previous: DirectionName | None = None,
        previous_checkpoint: int | None = None,
    ) -> tuple[DirectionName | None, float, bool]:
        """Choose once and report probability and whether learned counts supplied it."""
        legal_set = set(legal)
        if previous in _OPPOSITE and len(legal_set) > 1:
            legal_set.discard(_OPPOSITE[previous])
        if not legal_set:
            return None, 0.0, False

        tables = []
        if order == 2:
            tables.append(self.second_order.get((previous_checkpoint, checkpoint, arrival), {}))
        tables.append(self.first_order.get((checkpoint, arrival), {}))
        for counts in tables:
            available = {direction: count for direction, count in counts.items() if direction in legal_set}
            if available:
                best = max(available.values())
                selected = self.rng.choice(sorted(direction for direction, count in available.items() if count == best))
                total = sum(available.values())
                return selected, (available[selected] / total if total else 0.0), True
        return None, 0.0, False

    def fallback_direction(
        self, legal: Iterable[DirectionName], straight: DirectionName | None,
        pellet_direction: DirectionName | None, previous: DirectionName | None = None,
    ) -> DirectionName | None:
        legal_set = set(legal)
        candidates = legal_set - {_OPPOSITE[previous]} if previous in _OPPOSITE and len(legal_set) > 1 else legal_set
        if straight in candidates:
            return straight
        if pellet_direction in candidates:
            return pellet_direction
        return sorted(candidates)[0] if candidates else None


def direction_between(start: Tile, end: Tile) -> DirectionName | None:
    delta = (end[0] - start[0], end[1] - start[1])
    return next((name for name, value in _DELTAS.items() if value == delta), None)


def legal_directions(maze: Maze, tile: Tile) -> list[DirectionName]:
    neighbors = set(maze.pacman_neighbors(tile))
    return [name for name, (dr, dc) in _DELTAS.items() if (tile[0] + dr, tile[1] + dc) in neighbors]


def project_prediction(
    start: Tile,
    direction: DirectionName,
    maze: Maze,
    checkpoints: CheckpointIndex,
    model: MarkovModel,
    order: int,
    horizon: int = 7,
    previous_checkpoint: int | None = None,
    current_checkpoint: int | None = None,
    pellet_positions: set[Tile] | None = None,
) -> tuple[list[Tile], PredictionInfo]:
    """Project legal Pac-Man steps and capture the first decision's evidence."""
    path = [start]
    current = start
    heading = direction if direction in _DELTAS else "right"
    last_checkpoint = current_checkpoint
    previous_cp = previous_checkpoint
    seen_checkpoint = current_checkpoint
    pellets = pellet_positions or set()
    first_info: PredictionInfo | None = None

    for _ in range(max(0, horizon)):
        cp = checkpoints.at(current)
        legal = legal_directions(maze, current)
        chosen = None
        if len(legal) == 1 and legal[0] == _OPPOSITE.get(heading):
            break
        if cp is not None and cp != seen_checkpoint:
            chosen, probability, learned = model.predict_with_confidence(
                order, cp, heading, legal, heading, previous_cp
            )
            if chosen is None:
                chosen = model.fallback_direction(legal, heading, _pellet_exit(maze, current, legal, pellets), heading)
                learned = False
                probability = 0.0
            previous_cp, last_checkpoint, seen_checkpoint = last_checkpoint, cp, cp
            if first_info is None and chosen is not None:
                first_info = PredictionInfo(chosen, probability, not learned)
        if chosen not in legal:
            chosen = heading if heading in legal else model.fallback_direction(
                legal, heading, _pellet_exit(maze, current, legal, pellets), heading
            )
            if first_info is None and chosen is not None:
                first_info = PredictionInfo(chosen, 0.0, True)
        if chosen is None:
            break
        dr, dc = _DELTAS[chosen]
        nxt = (current[0] + dr, current[1] + dc)
        if not maze.is_pacman_walkable(nxt):
            break
        path.append(nxt)
        current, heading = nxt, chosen
        next_cp = checkpoints.at(current)
        if next_cp is None:
            seen_checkpoint = None
        elif next_cp != last_checkpoint:
            seen_checkpoint = None
    if first_info is None:
        initial_direction = direction_between(path[0], path[1]) if len(path) > 1 else heading
        first_info = PredictionInfo(initial_direction or heading, 0.0, True)
    return path, first_info


def project_path(
    start: Tile,
    direction: DirectionName,
    maze: Maze,
    checkpoints: CheckpointIndex,
    model: MarkovModel,
    order: int,
    horizon: int = 7,
    previous_checkpoint: int | None = None,
    current_checkpoint: int | None = None,
    pellet_positions: set[Tile] | None = None,
) -> list[Tile]:
    """Compatibility helper returning only the projected tile list."""
    path, _ = project_prediction(
        start, direction, maze, checkpoints, model, order, horizon,
        previous_checkpoint, current_checkpoint, pellet_positions,
    )
    return path


def _pellet_exit(maze: Maze, tile: Tile, legal: list[DirectionName], pellets: set[Tile]) -> DirectionName | None:
    if not pellets or not legal:
        return None
    # This is only used at a checkpoint when straight travel is blocked.
    options = []
    for name in legal:
        dr, dc = _DELTAS[name]
        first = (tile[0] + dr, tile[1] + dc)
        queue = [(first, 1)]
        seen = {first}
        cursor = 0
        closest = None
        while cursor < len(queue):
            pos, distance = queue[cursor]
            cursor += 1
            if pos in pellets:
                closest = distance
                break
            for neighbor in maze.pacman_neighbors(pos):
                if neighbor not in seen:
                    seen.add(neighbor)
                    queue.append((neighbor, distance + 1))
        if closest is not None:
            options.append((closest, name))
    return min(options)[1] if options else None
