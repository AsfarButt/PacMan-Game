"""
ai/registry.py – Maps brain names to classes and builds the brain dict.

Registering search brains and stubs:
- "stand_still" -> StandStillBrain
- "random_walk" -> RandomWalkBrain
- "frightened"  -> FrightenedBrain
- "bfs", "dfs", "ucs", "astar" -> SearchBrain instances
"""

from __future__ import annotations
from engine.config import GameConfig
from ai.stubs import RandomWalkBrain, StandStillBrain
from ai.search.brain import SearchBrain
from ai.frightened import FrightenedBrain
from ai.interceptor import InterceptorBrain


# Map of name -> brain class.
BRAIN_TYPES: dict[str, type] = {
    "stand_still": StandStillBrain,
    "random_walk": RandomWalkBrain,
    "frightened":  FrightenedBrain,
    "bfs":         SearchBrain,
    "dfs":         SearchBrain,
    "ucs":         SearchBrain,
    "astar":       SearchBrain,
}

# Ghost names in id order (matches maze.ghost_starts and config.ghost_brains keys).
_GHOST_NAMES = ["blinky", "pinky", "inky", "clyde"]


def build_brains(config: GameConfig, seed: int | None = None) -> dict[int, object]:
    """Create one brain instance per ghost according to config.ghost_brains.

    Builds one separate instance per ghost so each maintains its own
    cached path and stats.

    seed overrides config.seed if provided.
    """
    effective_seed = seed if seed is not None else config.seed
    brains: dict[int, object] = {}
    for ghost_id, name in enumerate(_GHOST_NAMES):
        brain_name = config.ghost_brains.get(name, "astar")
        brain_class = BRAIN_TYPES.get(brain_name)
        if brain_class is None:
            raise ValueError(
                f"Unknown brain type {brain_name!r} for ghost {name!r}. "
                f"Known types: {sorted(BRAIN_TYPES)}"
            )

        if brain_class is SearchBrain:
            brains[ghost_id] = SearchBrain(algorithm=brain_name)
        elif brain_class is RandomWalkBrain:
            brains[ghost_id] = RandomWalkBrain(effective_seed)
        else:
            try:
                brains[ghost_id] = brain_class(effective_seed)
            except TypeError:
                brains[ghost_id] = brain_class()

    brains[4] = InterceptorBrain(order=1, seed=effective_seed + 4)
    brains[5] = InterceptorBrain(order=2, seed=effective_seed + 5)

    return brains


def build_frightened_brains(config: GameConfig, seed: int | None = None) -> dict[int, object]:
    """Create one frightened brain instance per ghost."""
    effective_seed = seed if seed is not None else config.seed
    brain_class = BRAIN_TYPES.get(config.frightened_brain, FrightenedBrain)
    return {
        ghost_id: brain_class(seed=effective_seed + ghost_id, flee_radius=config.flee_radius)
        for ghost_id in range(6)
    }
