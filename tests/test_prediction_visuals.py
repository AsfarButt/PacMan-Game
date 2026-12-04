"""Prediction visuals consume saved Markov output without reshaping it."""

import os
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

from types import SimpleNamespace
import pygame

from engine.config import GameConfig
from engine.markov import PredictionInfo
from gui.prediction_visuals import PredictionVisuals


def test_visual_layer_keeps_prediction_path_target_and_confidence_unchanged():
    pygame.init()
    visuals = PredictionVisuals(GameConfig())
    path = [(10, 10), (10, 11), (9, 11), (8, 11)]
    original = list(path)
    target = path[-1]
    info = PredictionInfo(direction="right", probability=0.8, fallback=False)
    visuals.on_checkpoint((10, 10))
    visuals.on_prediction(4, path, target, info)

    saved = visuals.current[4]
    assert path == original
    assert saved.path == tuple(original)
    assert saved.target == target
    assert saved.info is info

    ghost = SimpleNamespace(pos=(8, 10))
    visuals.update(0.2, [None, None, None, None, ghost])
    assert saved.elapsed == 0.2
    visuals.update(0.0, [None, None, None, None, ghost])
    assert saved.elapsed == 0.2

    surface = pygame.Surface((360, 360))
    brain = SimpleNamespace(cached_path=[(8, 10), target])
    visuals.draw_under(surface, 16, (7, 7), [None, None, None, None, ghost], {4: brain})
    visuals.draw_over(surface, 16, (7, 7), [None, None, None, None, ghost])
    assert visuals._under is not None and visuals._over is not None
    pygame.quit()
