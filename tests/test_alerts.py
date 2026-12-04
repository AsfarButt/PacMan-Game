"""Queue, timing, duplicate, pause, and render checks for in-grid alerts."""

import os
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pygame

from engine.config import GameConfig
from gui.alerts import AlertManager


def test_alerts_collapse_stack_queue_pause_and_expire_independently():
    pygame.init()
    config = GameConfig(
        ALERT_DURATION=0.4,
        ALERT_IN_DURATION=0.1,
        ALERT_OUT_DURATION=0.1,
        ALERT_MAX_VISIBLE=2,
    )
    manager = AlertManager(config)
    manager.push_alert("Blinky released")
    manager.update(0.05)
    manager.push_alert("Blinky released")
    manager.push_alert("Pinky returned")
    manager.push_alert("Power pellet eaten")

    assert len(manager.active) == 2
    assert len(manager.pending) == 1
    assert manager.active[0].duplicate_count == 2

    manager.update(0.1)
    assert len(manager.active) == 2
    assert manager.active[-1].text == "Power pellet eaten"
    age = manager.active[-1].age
    manager.update(1.0, paused=True)
    assert manager.active[-1].age == age

    surface = pygame.Surface((420, 450))
    manager.update(0.05)
    manager.draw(surface, 10)
    manager.update(1.0)
    assert not manager.active
    pygame.quit()


def test_clear_discards_active_and_queued_alerts():
    manager = AlertManager(GameConfig())
    for index in range(6):
        manager.push_alert(f"Event {index}")
    manager.clear()
    assert manager.active == []
    assert manager.pending == []


def test_center_alert_pops_in_holds_fades_and_freezes_on_pause():
    pygame.init()
    config = GameConfig(ALERT_DURATION=0.3, ALERT_IN_DURATION=0.1, ALERT_OUT_DURATION=0.1)
    manager = AlertManager(config)
    manager.push_alert("Power pellet eaten", {"color": (255, 220, 100), "center": True})
    manager.push_alert("Blinky took BFS from Pinky", {"color": (255, 100, 150), "center": True})
    assert manager.center_active is not None
    assert len(manager.center_pending) == 1

    manager.update(0.08)
    age = manager.center_active.age
    manager.update(1.0, paused=True)
    assert manager.center_active.age == age

    surface = pygame.Surface((700, 500))
    manager.draw(surface, 16)
    manager.update(0.5)
    assert manager.center_active is not None
    assert manager.center_active.text == "Blinky took BFS from Pinky"
    manager.update(0.5)
    assert manager.center_active is None
    pygame.quit()
