"""
gui/assets.py – Robust asset loader and caching store.

Loads sprite images at startup, validates format, applies smooth scaling once,
and provides fast access in the render loop. If any asset is missing or invalid,
prints a single informative warning and falls back to procedural drawing.
"""

from __future__ import annotations
import json
from pathlib import Path
import pygame

from gui.theme import GHOST_SCALE, PACMAN_SCALE

SPRITES_DIR = Path(__file__).parent.parent / "assets" / "sprites"
GHOST_NAMES = ["blinky", "pinky", "inky", "clyde", "hicky", "dicky"]
INTERCEPTOR_GHOST_NAMES = {"hicky", "dicky"}


class AssetStore:
    """Pre-scaled and pre-rotated sprite store.

    Caches unscaled original images and rescales from originals on tile size change.
    Never rescales an already scaled copy. Caches scaled sprites by (name, size).
    """

    def __init__(self, tile: int, force_shapes: bool = False) -> None:
        self.tile = tile
        self.force_shapes = force_shapes

        # Original unscaled images loaded from disk
        self._raw_ghosts: dict[str, pygame.Surface | None] = {}
        self._raw_scared: pygame.Surface | None = None
        self._raw_scared_flash: pygame.Surface | None = None
        self._raw_pacman: list[pygame.Surface] = []

        # Scaled surfaces cache: (name, size) -> Surface
        self._scaled_cache: dict[tuple[str, int], pygame.Surface] = {}

        # Currently active scaled sprites
        self.ghost_sprites: dict[str, pygame.Surface | None] = {}
        self.scared_sprite: pygame.Surface | None = None
        self.scared_flash_sprite: pygame.Surface | None = None
        self.pacman_frames: dict[str, list[pygame.Surface]] = {}
        self.eye_cfg: dict = {}

        if not self.force_shapes:
            self._load_raw_images()
            self.rescale(self.tile)

    def _load_image(self, path: Path, label: str) -> pygame.Surface | None:
        """Load and validate an image file. Returns None on any error."""
        if not path.exists():
            return None
        try:
            surf = pygame.image.load(str(path))
            has_alpha = surf.get_masks()[3] != 0 or surf.get_colorkey() is not None
            if not has_alpha:
                print(f"Asset warning: {label} ({path.name}) has no alpha channel.")

            surf = surf.convert_alpha()
            w, h = surf.get_size()
            if w != h:
                print(f"Asset warning: {label} is not square ({w}x{h}); scaling to square.")
                target = max(w, h)
                surf = pygame.transform.smoothscale(surf, (target, target))
            return surf
        except Exception as e:
            print(f"Asset warning: Failed to load {label} from {path}: {e}")
            return None

    def _load_raw_images(self) -> None:
        """Load original unscaled images from disk once."""
        for name in GHOST_NAMES:
            filename = "ghost_white.png" if name in INTERCEPTOR_GHOST_NAMES else f"ghost_{name}.png"
            self._raw_ghosts[name] = self._load_image(SPRITES_DIR / filename, f"ghost_{name}")

        self._raw_scared = self._load_image(SPRITES_DIR / "ghost_scared.png", "ghost_scared")
        self._raw_scared_flash = self._load_image(SPRITES_DIR / "ghost_scared_flash.png", "ghost_scared_flash")

        self._raw_pacman = []
        for i in range(4):
            f = self._load_image(SPRITES_DIR / f"pacman_{i}.png", f"pacman_{i}")
            if f is not None:
                self._raw_pacman.append(f)

        cfg_path = SPRITES_DIR / "sprites.json"
        if cfg_path.exists():
            try:
                data = json.loads(cfg_path.read_text(encoding="utf-8"))
                self.eye_cfg = data.get("ghost", {})
            except Exception as e:
                print(f"Asset warning: Could not read sprites.json: {e}")
                self.eye_cfg = {}

    def rescale(self, new_tile: int) -> None:
        """Rescale all sprites from raw images to match new_tile."""
        self.tile = new_tile
        if self.force_shapes:
            return

        ghost_size = max(8, round(self.tile * GHOST_SCALE))
        pacman_size = max(8, round(self.tile * PACMAN_SCALE))

        # 1. Ghosts
        for name in GHOST_NAMES:
            raw = self._raw_ghosts.get(name)
            if raw is not None:
                key = (f"ghost_{name}", ghost_size)
                if key not in self._scaled_cache:
                    self._scaled_cache[key] = pygame.transform.smoothscale(raw, (ghost_size, ghost_size))
                self.ghost_sprites[name] = self._scaled_cache[key]
            else:
                self.ghost_sprites[name] = None

        # 2. Scared
        if self._raw_scared is not None:
            key = ("scared", ghost_size)
            if key not in self._scaled_cache:
                self._scaled_cache[key] = pygame.transform.smoothscale(self._raw_scared, (ghost_size, ghost_size))
            self.scared_sprite = self._scaled_cache[key]

        # 3. Scared flash
        if self._raw_scared_flash is not None:
            key = ("scared_flash", ghost_size)
            if key not in self._scaled_cache:
                self._scaled_cache[key] = pygame.transform.smoothscale(self._raw_scared_flash, (ghost_size, ghost_size))
            self.scared_flash_sprite = self._scaled_cache[key]
        elif self.scared_sprite is not None:
            bright = self.scared_sprite.copy()
            bright.fill((70, 70, 70), special_flags=pygame.BLEND_RGB_ADD)
            self.scared_flash_sprite = bright

        # 4. Pac-Man frames
        scaled_pm = []
        for i, raw in enumerate(self._raw_pacman):
            key = (f"pacman_{i}", pacman_size)
            if key not in self._scaled_cache:
                self._scaled_cache[key] = pygame.transform.smoothscale(raw, (pacman_size, pacman_size))
            scaled_pm.append(self._scaled_cache[key])

        if len(scaled_pm) == 4:
            self.pacman_frames["right"] = scaled_pm
            self.pacman_frames["left"] = [pygame.transform.flip(f, True, False) for f in scaled_pm]
            self.pacman_frames["up"] = [pygame.transform.rotate(f, 90) for f in scaled_pm]
            self.pacman_frames["down"] = [pygame.transform.rotate(f, 270) for f in scaled_pm]

    def get_ghost(self, name: str) -> pygame.Surface | None:
        """Get pre-scaled ghost sprite (or None for fallback)."""
        if self.force_shapes:
            return None
        return self.ghost_sprites.get(name.lower())

    def get_scared(self, flash: bool = False) -> pygame.Surface | None:
        """Get pre-scaled scared/flash sprite (or None for fallback)."""
        if self.force_shapes:
            return None
        if flash and self.scared_flash_sprite is not None:
            return self.scared_flash_sprite
        return self.scared_sprite

    def get_pacman(self, direction_name: str, openness: float) -> pygame.Surface | None:
        """Get pre-rotated Pac-Man frame according to mouth openness [0, 1]."""
        if self.force_shapes or not self.pacman_frames:
            return None
        frames = self.pacman_frames.get(direction_name, self.pacman_frames.get("right"))
        if not frames:
            return None
        idx = max(0, min(3, round(openness * 3)))
        return frames[idx]
