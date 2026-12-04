"""tests/test_logger.py – Tests for session logger and check_log.py (PRD 5.1 to 5.4).

Tests:
1. Header matches LOG_COLUMNS exactly.
2. Row count equals the number of Pac-Man moves counted from the engine over 300 ticks.
3. Determinism: identical input script gives identical CSV output file twice.
4. check_log.py validator accepts the generated session log.
"""

from __future__ import annotations
import csv
from pathlib import Path
import tempfile

from engine.config import GameConfig
from engine.game import Game
from engine.maze import load_maze
from engine.types import Status
from ai.registry import build_brains, build_frightened_brains
from ai.player import RandomPlayer
from datalog.session_logger import LOG_COLUMNS, SessionLogger
from tools.check_log import check_log_file

MAZE_PATH = Path(__file__).parent.parent / "maze" / "maze_v2.txt"


def _run_scripted_game(log_dir: Path, session_id: str) -> tuple[int, Path]:
    maze = load_maze(MAZE_PATH)
    config = GameConfig(
        seed=42,
        turn_buffer_ticks=10,
        ghost_speed_percent=70,
    )
    brains = build_brains(config, seed=42)
    f_brains = build_frightened_brains(config, seed=42)
    game = Game(maze, config, brains, seed=42, frightened_brains=f_brains)
    player = RandomPlayer(seed=42)

    pac_moves_count = 0
    with SessionLogger(log_dir=log_dir, session_id=session_id, tick_rate=32) as logger:
        prev_pm_pos = game.state.pacman.pos
        for _ in range(300):
            if game.state.status != Status.RUNNING:
                break
            d = player.act(game.view())
            game.step(d)
            if game.state.pacman.pos != prev_pm_pos:
                pac_moves_count += 1
                logger.log_move(game, d)
                prev_pm_pos = game.state.pacman.pos

    return pac_moves_count, logger.file_path


def test_logger_header_and_row_count():
    """Header matches LOG_COLUMNS; row count equals number of engine moves."""
    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_path = Path(tmp_dir)
        moves, log_file = _run_scripted_game(tmp_path, "test_session_1")

        assert log_file.exists()
        with open(log_file, "r", encoding="utf-8") as f:
            reader = csv.reader(f)
            header = next(reader)
            rows = list(reader)

        assert header == LOG_COLUMNS
        assert len(rows) == moves
        assert moves > 0


def test_logger_determinism():
    """Identical scripted game produces identical log output twice."""
    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_path = Path(tmp_dir)
        _, file1 = _run_scripted_game(tmp_path, "fixed_session_A")
        _, file2 = _run_scripted_game(tmp_path, "fixed_session_B")

        # Read contents, skipping the session_id column in rows to ensure deterministic payload
        lines1 = file1.read_text(encoding="utf-8").splitlines()
        lines2 = file2.read_text(encoding="utf-8").splitlines()

        assert len(lines1) == len(lines2)
        assert lines1[0] == lines2[0]  # Headers identical

        # Strip session_id prefix for exact payload equality
        for r1, r2 in zip(lines1[1:], lines2[1:]):
            parts1 = r1.split(",")[1:]
            parts2 = r2.split(",")[1:]
            assert parts1 == parts2


def test_check_log_accepts_file():
    """check_log.py accepts the generated session file without errors."""
    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_path = Path(tmp_dir)
        _, log_file = _run_scripted_game(tmp_path, "test_validation_session")
        assert check_log_file(log_file) is True
