"""Atomic JSON persistence for learned Markov transition counts."""

from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import tempfile
from typing import Any

from engine.markov import DirectionName, MarkovModel


class HistoryStore:
    """Owns the single history file and its last-known-good backup."""

    def __init__(
        self, path: str | Path, backup_path: str | Path,
        maze_hash: str, decay: float = 0.98,
    ) -> None:
        self.path = Path(path)
        self.backup_path = Path(backup_path)
        self.old_path = self.path.with_name("markov_history_old.json")
        self.maze_hash = maze_hash
        self.decay = decay
        self.model = MarkovModel()
        self.games_played = 0
        self.changed = False
        self.last_notice: str | None = None

    @staticmethod
    def _read(path: Path) -> dict[str, Any]:
        value = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(value, dict) or value.get("version") != 1:
            raise ValueError("unsupported history format")
        return value

    def _decode(self, data: dict[str, Any]) -> None:
        first = {}
        for checkpoint, arrivals in data.get("first_order", {}).items():
            for arrival_key, counts in arrivals.items():
                arrival = arrival_key.removeprefix("from_")
                first[(int(checkpoint), arrival)] = {
                    str(direction): float(count) for direction, count in counts.items()
                }
        second = {}
        for pair, arrivals in data.get("second_order", {}).items():
            previous, current = pair.split(">", 1)
            previous_id = None if previous == "None" else int(previous)
            for arrival_key, counts in arrivals.items():
                arrival = arrival_key.removeprefix("from_")
                second[(previous_id, int(current), arrival)] = {
                    str(direction): float(count) for direction, count in counts.items()
                }
        self.model.first_order.clear()
        self.model.first_order.update(first)
        self.model.second_order.clear()
        self.model.second_order.update(second)
        self.games_played = int(data.get("games_played", 0))

    def _fresh(self) -> None:
        self.model = MarkovModel()
        self.games_played = 0

    def load(self) -> MarkovModel:
        """Load main history, then backup; bad files never prevent startup."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if not self.path.exists() and not self.backup_path.exists():
            self._fresh()
            self.changed = True
            self.save(force=True)
            print(f"[history] created empty history at {self.path}")
            return self.model

        data = None
        source = None
        for candidate in (self.path, self.backup_path):
            if not candidate.is_file():
                continue
            try:
                data = self._read(candidate)
                source = candidate
                break
            except (OSError, ValueError, json.JSONDecodeError, TypeError) as exc:
                print(f"[history] could not read {candidate}: {exc}")
        if data is None:
            self._fresh()
            self.changed = True
            print("[history] starting fresh after main and backup failed")
            self.save(force=True)
            return self.model

        if data.get("maze_hash") != self.maze_hash:
            if self.path.exists():
                try:
                    self.old_path.unlink(missing_ok=True)
                    self.path.replace(self.old_path)
                except OSError as exc:
                    print(f"[history] could not archive old maze history: {exc}")
            self._fresh()
            self.changed = True
            self.last_notice = "Maze changed: new history"
            print("[history] maze changed; starting fresh history")
            self.save(force=True)
            return self.model

        try:
            self._decode(data)
            self.changed = source != self.path
        except (ValueError, TypeError, KeyError) as exc:
            self._fresh()
            self.changed = True
            print(f"[history] invalid counts; starting fresh: {exc}")
            self.save(force=True)
        return self.model

    def mark_changed(self) -> None:
        self.changed = True

    def finish_game(self) -> None:
        """Decay old observations once per finished game, then mark changed."""
        for table in (self.model.first_order, self.model.second_order):
            for key, counts in list(table.items()):
                retained = {
                    direction: value * self.decay
                    for direction, value in counts.items()
                    if value * self.decay >= 0.05
                }
                if retained:
                    table[key] = retained
                else:
                    table.pop(key, None)
        self.games_played += 1
        self.changed = True

    def reset(self) -> None:
        self._fresh()
        self.changed = True
        self.last_notice = "History reset"
        self.backup_path.unlink(missing_ok=True)
        self.path.unlink(missing_ok=True)
        self.save(force=True)

    def _document(self) -> dict[str, Any]:
        first: dict[str, dict[str, dict[str, float]]] = {}
        for (checkpoint, arrival), counts in sorted(self.model.first_order.items()):
            first.setdefault(str(checkpoint), {})[f"from_{arrival}"] = dict(sorted(counts.items()))
        second: dict[str, dict[str, dict[str, float]]] = {}
        for (previous, checkpoint, arrival), counts in sorted(
            self.model.second_order.items(), key=lambda item: str(item[0])
        ):
            key = f"{previous if previous is not None else 'None'}>{checkpoint}"
            second.setdefault(key, {})[f"from_{arrival}"] = dict(sorted(counts.items()))
        return {
            "version": 1,
            "maze_hash": self.maze_hash,
            "games_played": self.games_played,
            "last_updated": datetime.now(timezone.utc).isoformat(),
            "first_order": first,
            "second_order": second,
        }

    def save(self, force: bool = False) -> bool:
        """Atomically replace the main file, preserving the previous good copy."""
        if not force and not self.changed:
            return False
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if self.path.is_file():
            try:
                self._read(self.path)
                shutil.copy2(self.path, self.backup_path)
            except (OSError, ValueError, json.JSONDecodeError, TypeError):
                pass
        fd, temp_name = tempfile.mkstemp(prefix=f".{self.path.name}.", suffix=".tmp", dir=self.path.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
                json.dump(self._document(), handle, indent=2, sort_keys=True)
                handle.write("\n")
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temp_name, self.path)
            self.changed = False
            return True
        finally:
            try:
                os.unlink(temp_name)
            except FileNotFoundError:
                pass
