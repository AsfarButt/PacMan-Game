"""
tests/test_assets.py – Tests for asset loading, caching, scaling, and fallbacks.
"""

from __future__ import annotations
import os
import sys
from pathlib import Path
import pytest

# Ensure dummy video driver for headless testing
os.environ["SDL_VIDEODRIVER"] = "dummy"

sys.path.insert(0, str(Path(__file__).parent.parent))

import pygame
from gui.assets import AssetStore


@pytest.fixture(scope="module", autouse=True)
def init_pygame():
    pygame.init()
    # Must create a tiny display surface for convert_alpha()
    pygame.display.set_mode((1, 1))
    yield
    pygame.quit()


def test_missing_file_returns_none_without_raising(tmp_path):
    """Missing asset returns None without raising exceptions."""
    store = AssetStore(tile=20, force_shapes=False)
    # Check loading a non-existent asset directly through _load_image
    result = store._load_image(tmp_path / "non_existent.png", "test")
    assert result is None


def test_non_square_or_non_alpha_warns_and_still_loads(tmp_path, capsys):
    """Non-square or non-alpha images warn and scale properly without crashing."""
    # Create a non-square surface without alpha
    surf = pygame.Surface((30, 50))  # no SRCALPHA
    surf.fill((255, 0, 0))
    test_file = tmp_path / "odd_shape.png"
    pygame.image.save(surf, str(test_file))

    store = AssetStore(tile=20)
    loaded = store._load_image(test_file, "odd_shape")
    captured = capsys.readouterr().out

    assert loaded is not None
    # Must be scaled to square
    assert loaded.get_width() == loaded.get_height()
    assert "Asset warning" in captured


def test_asset_store_caches_ghost_sprites():
    """Existing ghost sprites in assets/sprites/ are loaded and scaled."""
    store = AssetStore(tile=30)
    blinky = store.get_ghost("blinky")
    if blinky is not None:
        assert blinky.get_width() == 30
        assert blinky.get_height() == 30


def test_hicky_and_dicky_use_the_shared_white_sprite():
    store = AssetStore(tile=30)
    hicky = store.get_ghost("Hicky")
    dicky = store.get_ghost("Dicky")

    assert hicky is not None and dicky is not None
    assert hicky.get_size() == dicky.get_size()
    assert hicky.get_at((0, 0)).a == 0
    center_rgb = hicky.get_at((hicky.get_width() // 2, hicky.get_height() // 2))[:3]
    assert min(center_rgb) >= 245


def test_force_shapes_flag_returns_none_for_all():
    """When force_shapes is True, all getters return None (enabling fallbacks)."""
    store = AssetStore(tile=25, force_shapes=True)
    assert store.get_ghost("blinky") is None
    assert store.get_scared() is None
    assert store.get_pacman("right", 0.5) is None


def test_no_asset_load_inside_draw_path(monkeypatch):
    """Assets are loaded only once at init, never during retrieval."""
    store = AssetStore(tile=20)

    # Monkeypatch _load_image to detect if it gets called again
    def boom(*args, **kwargs):
        raise RuntimeError("Asset loading occurred during draw!")

    monkeypatch.setattr(store, "_load_image", boom)

    # Calling getters multiple times should not call load
    for _ in range(10):
        _ = store.get_ghost("blinky")
        _ = store.get_scared()
        _ = store.get_pacman("right", 0.5)
