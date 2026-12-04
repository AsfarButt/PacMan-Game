"""tools/check_log.py – Session log validator (PRD 5.3).

Usage:
    python tools/check_log.py <path/to/session_*.csv>

Checks:
- Header matches LOG_COLUMNS exactly
- No empty cells
- move_index increases by 1
- player positions are walkable and 1 tile apart between successive moves (or life lost reset)
- prints short summary (rows, moves, session length, pellets eaten)
"""

from __future__ import annotations
import csv
import sys
from pathlib import Path

# Add project root to sys.path
sys.path.insert(0, str(Path(__file__).parent.parent))

from datalog.session_logger import LOG_COLUMNS
from engine.maze import load_maze

MAZE_PATH = Path(__file__).parent.parent / "maze" / "maze_v2.txt"


def check_log_file(file_path: Path) -> bool:
    """Validate a CSV session log file."""
    if not file_path.exists():
        print(f"FAIL: File not found: {file_path}")
        return False

    maze = load_maze(MAZE_PATH)
    print(f"Checking session log: {file_path}")

    ok = True

    def fail(msg: str) -> None:
        nonlocal ok
        print(f"  FAIL: {msg}")
        ok = False

    with open(file_path, "r", encoding="utf-8") as f:
        reader = csv.reader(f)
        try:
            header = next(reader)
        except StopIteration:
            fail("File is completely empty.")
            return False

        if header != LOG_COLUMNS:
            fail(f"Header mismatch!\n  Expected: {LOG_COLUMNS}\n  Got:      {header}")

        rows = list(reader)

    if not rows:
        print("  WARNING: Log file has header but 0 move rows.")
        return ok

    total_rows = len(rows)
    prev_move_idx = -1
    prev_pos: tuple[int, int] | None = None
    prev_lives: int | None = None
    start_tick = int(rows[0][1])
    end_tick = int(rows[-1][1])
    initial_pellets = int(rows[0][6])
    final_pellets = int(rows[-1][6])

    for line_num, row in enumerate(rows, start=2):
        if len(row) != len(LOG_COLUMNS):
            fail(f"Line {line_num}: expected {len(LOG_COLUMNS)} columns, got {len(row)}.")
            continue

        if any(cell == "" or cell is None for cell in row):
            fail(f"Line {line_num}: contains empty cell: {row}")

        move_idx = int(row[2])
        if prev_move_idx == -1:
            if move_idx != 0:
                fail(f"Line {line_num}: initial move_index is {move_idx}, expected 0.")
        else:
            if move_idx != prev_move_idx + 1:
                fail(f"Line {line_num}: move_index jumped from {prev_move_idx} to {move_idx}.")

        prev_move_idx = move_idx

        # Player position checks
        r = int(row[3])
        c = int(row[4])
        pos = (r, c)
        lives = int(row[7])

        if not maze.in_bounds(pos) or not maze.is_pacman_walkable(pos):
            fail(f"Line {line_num}: non-walkable player position {pos}.")

        if prev_pos is not None:
            dist = abs(pos[0] - prev_pos[0]) + abs(pos[1] - prev_pos[1])
            if dist != 1:
                # Allowed only if life was lost and player respawned at start
                if prev_lives is not None and lives < prev_lives and pos == maze.pacman_start:
                    pass
                else:
                    fail(f"Line {line_num}: player position jump from {prev_pos} to {pos} (dist={dist}).")

        prev_pos = pos
        prev_lives = lives

    pellets_eaten = initial_pellets - final_pellets
    session_length_ticks = end_tick - start_tick

    print(f"Header: valid ✓")
    print(f"Rows checked: {total_rows}")
    print(f"Move count: {total_rows}")
    print(f"Session length: {session_length_ticks} ticks (tick {start_tick} -> {end_tick})")
    print(f"Pellets eaten: {pellets_eaten}")

    if ok:
        print("Log check PASSED ✓")
    else:
        print("Log check FAILED ✗")

    return ok


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python tools/check_log.py <path/to/session_*.csv>")
        sys.exit(1)
    file_path = Path(sys.argv[1])
    success = check_log_file(file_path)
    sys.exit(0 if success else 1)
