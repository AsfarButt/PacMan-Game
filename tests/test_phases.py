"""
tests/test_phases.py – Tests for the GUI phase state machine (pure Python).
"""

from gui.phases import GamePhase, PhaseStateMachine


def test_initial_state_ready():
    """By default, the state machine starts in READY."""
    sm = PhaseStateMachine(autostart=False)
    assert sm.is_ready()
    assert sm.phase == GamePhase.READY


def test_initial_state_autostart():
    """With autostart=True, the state machine starts in RUNNING."""
    sm = PhaseStateMachine(autostart=True)
    assert sm.is_running()
    assert sm.phase == GamePhase.RUNNING


def test_ready_non_direction_key_stays_ready():
    """Non-direction key while in READY keeps phase as READY."""
    sm = PhaseStateMachine(autostart=False)
    sm.on_non_direction_key()
    assert sm.is_ready()


def test_ready_pause_ignored():
    """Pause toggle while in READY is ignored (pause works only while running)."""
    sm = PhaseStateMachine(autostart=False)
    toggled = sm.on_pause_toggle()
    assert not toggled
    assert sm.is_ready()


def test_ready_direction_key_starts_game():
    """Pressing a direction key leaves READY and enters RUNNING."""
    sm = PhaseStateMachine(autostart=False)
    started = sm.on_direction_pressed()
    assert started
    assert sm.is_running()


def test_running_pause_unpause():
    """Pause toggles between RUNNING and PAUSED."""
    sm = PhaseStateMachine(autostart=True)
    assert sm.is_running()
    assert sm.on_pause_toggle()
    assert sm.is_paused()
    assert sm.on_pause_toggle()
    assert sm.is_running()


def test_life_lost_and_death_freeze_enters_ready():
    """Life lost enters death freeze; death freeze completion enters READY."""
    sm = PhaseStateMachine(autostart=True)
    sm.on_life_lost()
    assert sm.is_death_freeze()
    sm.on_death_freeze_complete()
    assert sm.is_ready()


def test_restart_enters_ready():
    """Restarting enters READY regardless of current phase."""
    for initial in [True, False]:
        sm = PhaseStateMachine(autostart=initial)
        sm.on_restart()
        assert sm.is_ready()
