"""datalog/session_logger.py – Session data logger for ML training (PRD 5.1 to 5.3).

Logs one row per Pac-Man move into a CSV file.
Zero engine changes: reads existing state, maze, and events.
"""

from __future__ import annotations
import csv
from datetime import datetime
from pathlib import Path

from ai.grid_graph import make_ghost_neighbors
from ai.search.bfs import bfs
from engine.game import Game
from engine.types import Direction

LOG_COLUMNS = [
    "session_id",
    "tick",
    "move_index",
    "player_row",
    "player_col",
    "player_move",
    "pellets_left",
    "lives_left",
    "score",
    "frightened",
    "power_ms_left",
    "blinky_row",
    "blinky_col",
    "blinky_algo",
    "blinky_dist",
    "pinky_row",
    "pinky_col",
    "pinky_algo",
    "pinky_dist",
    "inky_row",
    "inky_col",
    "inky_algo",
    "inky_dist",
    "clyde_row",
    "clyde_col",
    "clyde_algo",
    "clyde_dist",
]

_GHOST_NAMES = ["blinky", "pinky", "inky", "clyde"]


class SessionLogger:
    """CSV logger that writes one row each time Pac-Man enters a new tile."""

    def __init__(
        self,
        log_dir: str | Path = "logs",
        session_id: str | None = None,
        tick_rate: int = 32,
    ) -> None:
        self.log_dir = Path(log_dir)
        self.log_dir.mkdir(parents=True, exist_ok=True)

        now = datetime.now()
        self.session_id = session_id or now.strftime("%Y%m%d_%H%M%S")
        self.file_path = self.log_dir / f"session_{self.session_id}.csv"

        self.tick_rate = tick_rate
        self.move_index = 0
        self._file = open(self.file_path, "w", newline="", encoding="utf-8")
        self._writer = csv.writer(self._file)
        self._writer.writerow(LOG_COLUMNS)
        self._file.flush()

    def log_move(self, game: Game, move_dir: Direction) -> None:
        """Record one move row when Pac-Man enters a new tile."""
        state = game.state
        maze = game.maze
        pm = state.pacman

        dir_str = move_dir.name if move_dir != Direction.NONE else pm.direction.name
        frightened_val = 1 if state.power_ticks_left > 0 else 0
        power_ms = round((state.power_ticks_left / self.tick_rate) * 1000, 1)

        row: list[object] = [
            self.session_id,
            state.tick,
            self.move_index,
            pm.pos[0],
            pm.pos[1],
            dir_str,
            len(state.pellets),
            state.lives,
            state.score,
            frightened_val,
            power_ms,
        ]

        # Ghost columns
        for idx, g_name in enumerate(_GHOST_NAMES):
            ghost = state.ghosts[idx] if idx < len(state.ghosts) else None
            if ghost is None:
                row.extend([-1, -1, "none", -1])
                continue

            # Algo name from brain
            brain = game.brains.get(ghost.id)
            algo_name = getattr(brain, "name", None) or game.config.ghost_brains.get(g_name, "unknown")

            # Distance via BFS from section 4 (steps, not cost)
            nb_func = make_ghost_neighbors(maze, released=ghost.released)
            bfs_res = bfs(ghost.pos, pm.pos, nb_func)
            if bfs_res.found:
                dist = len(bfs_res.path) - 1
            else:
                # If unreleased in house or unreachable, fallback to Manhattan distance
                dist = abs(ghost.pos[0] - pm.pos[0]) + abs(ghost.pos[1] - pm.pos[1])

            row.extend([ghost.pos[0], ghost.pos[1], algo_name, dist])

        self._writer.writerow(row)
        self.move_index += 1

    def flush(self) -> None:
        """Flush unwritten data to disk."""
        if not self._file.closed:
            self._file.flush()

    def close(self) -> None:
        """Close log file."""
        if not self._file.closed:
            self._file.flush()
            self._file.close()

    def __enter__(self) -> "SessionLogger":
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.close()
