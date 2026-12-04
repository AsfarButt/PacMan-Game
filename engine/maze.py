"""
engine/maze.py – Maze loading and tile-level queries.

The Maze class is immutable after construction: nothing should ever modify
grid data.  All game-logic queries (is this walkable? what are the neighbours?)
live here so the rest of the engine never has to look at raw characters.

Coordinate convention: (row, col), 0-indexed, row 0 at the top.
"""

from __future__ import annotations
import hashlib
from collections import deque
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator


# ---------------------------------------------------------------------------
# Tile representation
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Tile:
    """Everything the engine needs to know about one grid cell.

    char         – original character from the file (kept for debugging/tools)
    wall         – Pac-Man and ghosts cannot enter
    pellet       – starts True for '.' and 'o' tiles; consumed at runtime (via GameState)
    door         – ghost-house door; ghosts pre-release can pass, Pac-Man cannot
    house        – ghost-house interior; Pac-Man cannot enter
    cost         – movement cost (1 normal, 3 for future '~' mud tiles)
    power_pellet – True for 'o' tiles (super pellet that frightens ghosts)
    """
    char:         str
    wall:         bool
    pellet:       bool
    door:         bool
    house:        bool
    cost:         int
    power_pellet: bool = False
    mud:          bool = False


# Characters the loader recognises.  Anything else is an error.
_KNOWN_CHARS = set("#. PG-~o")


def _char_to_tile(ch: str, row: int, col: int) -> Tile:
    """Convert a single maze character to a Tile.

    'house' is filled in later by _mark_house() because it requires
    flood-fill knowledge of the whole grid.
    """
    if ch not in _KNOWN_CHARS:
        raise ValueError(
            f"Unknown maze character {ch!r} at row {row}, col {col}. "
            f"Known characters: {sorted(_KNOWN_CHARS)}"
        )
    return Tile(
        char=ch,
        wall=(ch == "#"),
        pellet=(ch in (".", "o")),   # both normal and power pellets
        door=(ch == "-"),
        house=False,                 # filled in by _mark_house()
        cost=(3 if ch == "~" else 1),
        power_pellet=(ch == "o"),
        mud=(ch == "~"),
    )


# ---------------------------------------------------------------------------
# Maze class
# ---------------------------------------------------------------------------

class Maze:
    """Immutable grid of Tiles with spatial query methods.

    Build with load_maze(); do not construct directly.
    """

    def __init__(self, tiles: list[list[Tile]]) -> None:
        # tiles[row][col] – stored as a plain list for O(1) access
        self._tiles: list[list[Tile]] = tiles
        self.rows: int = len(tiles)
        self.cols: int = len(tiles[0]) if tiles else 0

        # Pre-compute helper sets (all immutable after init)
        self._pacman_start: tuple[int, int] = self._find_unique("P")
        ghost_chars = self._find_all("G")
        # Sort ghosts in row-major order: top-left first.
        self._ghost_starts: list[tuple[int, int]] = sorted(ghost_chars)
        self._door_tiles: list[tuple[int, int]] = sorted(self._find_all("-"))
        # Initial pellets include both '.' and 'o' tiles
        self._initial_pellets: frozenset[tuple[int, int]] = frozenset(
            self._find_all(".") + self._find_all("o")
        )
        # Power pellets: only 'o' tiles
        self._power_pellets: frozenset[tuple[int, int]] = frozenset(
            self._find_all("o")
        )

        # Minimum cost across all walkable tiles (admissible heuristic multiplier).
        walkable_costs = [t.cost for row in tiles for t in row if not t.wall]
        self.min_cost: int = min(walkable_costs, default=1)

        # Precompute ghost-walkable and pacman-walkable adjacency lists
        # in fixed order (UP, DOWN, LEFT, RIGHT) for O(1) neighbour queries.
        self._ghost_nb_released: dict[tuple[int, int], list[tuple[int, int]]] = {}
        self._ghost_nb_unreleased: dict[tuple[int, int], list[tuple[int, int]]] = {}
        self._pacman_nb: dict[tuple[int, int], list[tuple[int, int]]] = {}

        for r in range(self.rows):
            for c in range(self.cols):
                pos = (r, c)
                candidates = [(r - 1, c), (r + 1, c), (r, c - 1), (r, c + 1)]
                in_bound_cands = [p for p in candidates if self.in_bounds(p)]

                self._ghost_nb_released[pos] = [
                    p for p in in_bound_cands if self.is_ghost_walkable(p, released=True)
                ]
                self._ghost_nb_unreleased[pos] = [
                    p for p in in_bound_cands if self.is_ghost_walkable(p, released=False)
                ]
                self._pacman_nb[pos] = [
                    p for p in in_bound_cands if self.is_pacman_walkable(p)
                ]

    # ------------------------------------------------------------------
    # Construction helpers
    # ------------------------------------------------------------------

    def _find_unique(self, ch: str) -> tuple[int, int]:
        """Return the single tile whose char is ch; raise if not exactly one."""
        found = self._find_all(ch)
        if len(found) != 1:
            raise ValueError(
                f"Expected exactly 1 '{ch}' tile, found {len(found)}: {found}"
            )
        return found[0]

    def _find_all(self, ch: str) -> list[tuple[int, int]]:
        """Return all (row, col) positions whose char is ch."""
        return [
            (r, c)
            for r, row in enumerate(self._tiles)
            for c, tile in enumerate(row)
            if tile.char == ch
        ]

    # ------------------------------------------------------------------
    # Public accessors
    # ------------------------------------------------------------------

    def tile(self, pos: tuple[int, int]) -> Tile:
        """Return the Tile at pos=(row, col)."""
        r, c = pos
        return self._tiles[r][c]

    def is_wall(self, pos: tuple[int, int]) -> bool:
        """True if pos is a wall (neither Pac-Man nor ghosts may enter)."""
        return self._tiles[pos[0]][pos[1]].wall

    def is_door(self, pos: tuple[int, int]) -> bool:
        """True if pos is the ghost-house door."""
        return self._tiles[pos[0]][pos[1]].door

    def is_house(self, pos: tuple[int, int]) -> bool:
        """True if pos is part of the ghost-house interior."""
        return self._tiles[pos[0]][pos[1]].house

    def cost(self, pos: tuple[int, int]) -> int:
        """Movement cost for entering pos (1 normal, 3 for mud '~')."""
        return self._tiles[pos[0]][pos[1]].cost

    def is_mud(self, pos: tuple[int, int]) -> bool:
        """True if pos is a mud tile ('~')."""
        return self._tiles[pos[0]][pos[1]].mud

    def in_bounds(self, pos: tuple[int, int]) -> bool:
        """True if pos lies within the grid."""
        r, c = pos
        return 0 <= r < self.rows and 0 <= c < self.cols

    def is_pacman_walkable(self, pos: tuple[int, int]) -> bool:
        """True if Pac-Man may step onto pos.

        Pac-Man cannot enter walls, doors, or house tiles.
        """
        t = self._tiles[pos[0]][pos[1]]
        return not t.wall and not t.door and not t.house

    def is_ghost_walkable(
        self, pos: tuple[int, int], released: bool = True
    ) -> bool:
        """True if a ghost may step onto pos.

        Before release (released=False): ghost can be in house/door.
        After release (released=True): house interior and door become walls.

        We pass 'released' so we never mutate the maze.
        """
        t = self._tiles[pos[0]][pos[1]]
        if t.wall:
            return False
        if released and (t.house or t.door):
            return False
        return True

    def neighbors(
        self, pos: tuple[int, int], released: bool = True
    ) -> list[tuple[int, int]]:
        """Ghost-walkable 4-neighbours of pos in fixed order: UP, DOWN, LEFT, RIGHT.

        Returns only tiles that are within bounds and ghost-walkable.
        O(1) lookup from precomputed adjacency lists.
        """
        if released:
            return self._ghost_nb_released.get(pos, [])
        return self._ghost_nb_unreleased.get(pos, [])

    def pacman_neighbors(self, pos: tuple[int, int]) -> list[tuple[int, int]]:
        """Pac-Man-walkable 4-neighbours of pos (walls, doors, house excluded)."""
        return self._pacman_nb.get(pos, [])

    def clone_with_mud(self, mud_tiles: set[tuple[int, int]]) -> "Maze":
        """Return a new Maze with specified walkable tiles replaced with mud (~, cost 3)."""
        new_tiles: list[list[Tile]] = []
        for r, row in enumerate(self._tiles):
            new_row: list[Tile] = []
            for c, t in enumerate(row):
                if (r, c) in mud_tiles and not t.wall and not t.door:
                    new_tile = Tile(
                        char="~",
                        wall=False,
                        pellet=False,
                        door=False,
                        house=t.house,
                        cost=3,
                        mud=True,
                    )
                    new_row.append(new_tile)
                else:
                    new_row.append(t)
            new_tiles.append(new_row)
        return Maze(new_tiles)

    # ------------------------------------------------------------------
    # Named positions
    # ------------------------------------------------------------------

    @property
    def pacman_start(self) -> tuple[int, int]:
        """The 'P' tile – where Pac-Man spawns."""
        return self._pacman_start

    @property
    def ghost_starts(self) -> list[tuple[int, int]]:
        """List of 'G' tiles in row-major order: Blinky, Pinky, Inky, Clyde."""
        return list(self._ghost_starts)

    @property
    def door_tiles(self) -> list[tuple[int, int]]:
        """The '-' tiles (ghost-house door), sorted."""
        return list(self._door_tiles)

    @property
    def initial_pellets(self) -> frozenset[tuple[int, int]]:
        """All '.' and 'o' tiles at game start (collectible pellets)."""
        return self._initial_pellets

    @property
    def power_pellets(self) -> frozenset[tuple[int, int]]:
        """All 'o' tiles (power pellets that frighten ghosts)."""
        return self._power_pellets

    @property
    def house_tiles(self) -> frozenset[tuple[int, int]]:
        """All tiles marked as ghost-house interior."""
        return frozenset(
            (r, c)
            for r, row in enumerate(self._tiles)
            for c, tile in enumerate(row)
            if tile.house
        )

    # ------------------------------------------------------------------
    # Iteration helpers (used by tools)
    # ------------------------------------------------------------------

    def all_positions(self) -> Iterator[tuple[int, int]]:
        """Iterate over every (row, col) in the grid."""
        for r in range(self.rows):
            for c in range(self.cols):
                yield r, c

    def walkable_positions(self) -> list[tuple[int, int]]:
        """All non-wall positions (Pac-Man + ghost combined view)."""
        return [
            (r, c)
            for r in range(self.rows)
            for c in range(self.cols)
            if not self._tiles[r][c].wall
        ]


# ---------------------------------------------------------------------------
# House flood-fill
# ---------------------------------------------------------------------------

def _mark_house(tiles: list[list[Tile]], ghost_positions: list[tuple[int, int]]) -> None:
    """Mark all tiles connected to a G tile (through ' ' and 'G') as house=True.

    We replace the Tile objects in-place (using object.__setattr__ on the
    frozen dataclass only here during construction, before the Maze is handed
    out to anyone).
    """
    rows = len(tiles)
    cols = len(tiles[0])
    visited: set[tuple[int, int]] = set()
    queue: deque[tuple[int, int]] = deque(ghost_positions)
    for pos in ghost_positions:
        visited.add(pos)

    while queue:
        r, c = queue.popleft()
        # Mark this tile as house (use object.__setattr__ to bypass frozen)
        old = tiles[r][c]
        new = Tile(
            char=old.char,
            wall=old.wall,
            pellet=old.pellet,
            door=old.door,
            house=True,
            cost=old.cost,
        )
        tiles[r][c] = new
        # Flood-fill through ' ' and 'G' tiles only (not door '-')
        for nr, nc in [(r - 1, c), (r + 1, c), (r, c - 1), (r, c + 1)]:
            if 0 <= nr < rows and 0 <= nc < cols and (nr, nc) not in visited:
                ch = tiles[nr][nc].char
                if ch in (" ", "G"):
                    visited.add((nr, nc))
                    queue.append((nr, nc))


# ---------------------------------------------------------------------------
# Public loader
# ---------------------------------------------------------------------------

def parse_maze(text: str) -> Maze:
    """Parse maze string and return an immutable Maze object."""
    # Normalise line endings (handle CRLF just in case)
    text = text.replace("\r\n", "\n").replace("\r", "\n")

    # Strip a single trailing newline if present
    if text.endswith("\n"):
        text = text[:-1]

    raw_rows = text.split("\n")
    if not raw_rows:
        raise ValueError("Maze string is empty.")

    expected_cols = len(raw_rows[0])
    tiles: list[list[Tile]] = []
    for r, raw in enumerate(raw_rows):
        if len(raw) != expected_cols:
            raise ValueError(
                f"Row {r} has {len(raw)} columns but row 0 has {expected_cols}."
            )
        row: list[Tile] = []
        for c, ch in enumerate(raw):
            row.append(_char_to_tile(ch, r, c))
        tiles.append(row)

    # Find ghost start positions before marking house
    ghost_positions = [
        (r, c)
        for r, row in enumerate(tiles)
        for c, tile in enumerate(row)
        if tile.char == "G"
    ]

    if ghost_positions:
        # Mark house interior via flood-fill
        _mark_house(tiles, ghost_positions)

    return Maze(tiles)


def load_maze(path: str | Path) -> Maze:
    """Read a maze file and return an immutable Maze object.

    The file must use LF line endings.  Each row must have the same length.
    Raises ValueError for any structural problem.
    """
    path = Path(path)
    text = path.read_text(encoding="ascii")
    return parse_maze(text)


# ---------------------------------------------------------------------------
# SHA-256 helper (used by check_maze.py and test_maze.py)
# ---------------------------------------------------------------------------

def maze_sha256(path: str | Path) -> str:
    """Return the hex SHA-256 of the maze file's raw bytes."""
    data = Path(path).read_bytes()
    return hashlib.sha256(data).hexdigest()
