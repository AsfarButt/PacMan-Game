"""
gui/phases.py – Pure-Python GUI game phase state machine.

Zero pygame imports. Controls GUI phase transitions:
READY -> RUNNING -> PAUSED -> RUNNING
                 -> DEATH_FREEZE -> READY
                 -> WON / LOST
"""

from __future__ import annotations
from enum import Enum, auto


class GamePhase(Enum):
    """High-level GUI state phases."""
    READY = auto()
    RUNNING = auto()
    PAUSED = auto()
    DEATH_FREEZE = auto()
    WON = auto()
    LOST = auto()


class PhaseStateMachine:
    """Manages GUI phase transitions without depending on pygame."""

    def __init__(self, autostart: bool = False) -> None:
        self.phase: GamePhase = GamePhase.RUNNING if autostart else GamePhase.READY

    def is_ready(self) -> bool:
        return self.phase == GamePhase.READY

    def is_running(self) -> bool:
        return self.phase == GamePhase.RUNNING

    def is_paused(self) -> bool:
        return self.phase == GamePhase.PAUSED

    def is_death_freeze(self) -> bool:
        return self.phase == GamePhase.DEATH_FREEZE

    def on_direction_pressed(self) -> bool:
        """Called when a direction key (arrows or WASD) is pressed.

        Returns True if this key started the game from READY.
        """
        if self.phase == GamePhase.READY:
            self.phase = GamePhase.RUNNING
            return True
        return False

    def on_non_direction_key(self) -> None:
        """Non-direction key pressed during READY: remains in READY."""
        pass

    def on_pause_toggle(self) -> bool:
        """Toggle pause. Only allowed while RUNNING or PAUSED (not in READY)."""
        if self.phase == GamePhase.RUNNING:
            self.phase = GamePhase.PAUSED
            return True
        elif self.phase == GamePhase.PAUSED:
            self.phase = GamePhase.RUNNING
            return True
        return False

    def on_life_lost(self) -> None:
        """Trigger death freeze."""
        self.phase = GamePhase.DEATH_FREEZE

    def on_death_freeze_complete(self) -> None:
        """After death freeze finishes, enter READY phase."""
        self.phase = GamePhase.READY

    def on_restart(self) -> None:
        """Restarting enters READY phase."""
        self.phase = GamePhase.READY

    def on_game_won(self) -> None:
        self.phase = GamePhase.WON

    def on_game_lost(self) -> None:
        self.phase = GamePhase.LOST
