"""Central in-grid toast queue for short game-state notifications."""

from __future__ import annotations
from dataclasses import dataclass
import pygame

from engine.config import GameConfig


@dataclass
class Alert:
    text: str
    color: tuple[int, int, int]
    age: float = 0.0
    duplicate_count: int = 1
    last_seen: float = 0.0
    visual_y: float | None = None
    forced_out: bool = False
    exit_age: float = 0.0
    centered: bool = False


class AlertManager:
    """Owns notification text, duplicate collapse, stacking, and animation."""

    def __init__(self, config: GameConfig) -> None:
        self.config = config
        self.active: list[Alert] = []
        self.pending: list[Alert] = []
        self.center_active: Alert | None = None
        self.center_pending: list[Alert] = []
        self.elapsed = 0.0
        self.frame_dt = 0.0
        self._font: pygame.font.Font | None = None
        self._font_tile_size = -1

    def clear(self) -> None:
        self.active.clear()
        self.pending.clear()
        self.center_active = None
        self.center_pending.clear()
        self.elapsed = 0.0

    def push_alert(
        self,
        text: str,
        options: dict[str, object] | None = None,
    ) -> None:
        options = options or {}
        color = options.get("color", (215, 225, 240))
        centered = bool(options.get("center", False))
        for alert in (*self.active, *self.pending, *self.center_pending):
            if alert.text == text and self.elapsed - alert.last_seen <= self.config.ALERT_STACK_WINDOW:
                alert.duplicate_count += 1
                alert.last_seen = self.elapsed
                return
        if (
            self.center_active is not None
            and self.center_active.text == text
            and self.elapsed - self.center_active.last_seen <= self.config.ALERT_STACK_WINDOW
        ):
            self.center_active.duplicate_count += 1
            self.center_active.last_seen = self.elapsed
            return

        alert = Alert(text=text, color=color, last_seen=self.elapsed, centered=centered)
        if centered:
            if self.center_active is None:
                self.center_active = alert
            else:
                self.center_pending.append(alert)
            return
        if len(self.active) < self.config.ALERT_MAX_VISIBLE:
            self.active.append(alert)
            return

        self.pending.append(alert)
        oldest = next((a for a in self.active if not a.forced_out), None)
        if oldest is not None:
            oldest.forced_out = True

    def update(self, dt: float, paused: bool = False) -> None:
        """Advance timers from frame delta time; pause freezes all alert motion."""
        self.frame_dt = 0.0 if paused else max(0.0, dt)
        if paused:
            return
        self.elapsed += self.frame_dt
        lifetime = (
            self.config.ALERT_IN_DURATION
            + self.config.ALERT_DURATION
            + self.config.ALERT_OUT_DURATION
        )
        for alert in self.active:
            if alert.forced_out:
                alert.exit_age += self.frame_dt
            else:
                alert.age += self.frame_dt
        self.active = [
            a for a in self.active
            if (a.exit_age < self.config.ALERT_OUT_DURATION if a.forced_out else a.age < lifetime)
        ]
        while self.pending and len(self.active) < self.config.ALERT_MAX_VISIBLE:
            self.active.append(self.pending.pop(0))

        if self.center_active is not None:
            self.center_active.age += self.frame_dt
            if self.center_active.age >= lifetime:
                self.center_active = self.center_pending.pop(0) if self.center_pending else None

    def draw(self, surface: pygame.Surface, tile_size: int) -> None:
        if not self.active and self.center_active is None:
            return
        if self._font is None or tile_size != self._font_tile_size:
            font_size = self._font_size(tile_size, important=False)
            self._font = pygame.font.SysFont("Arial", font_size, bold=True)
            self._font_tile_size = tile_size
        font = self._font
        width, height = surface.get_size()
        gap = 8
        card_h = font.get_height() + 20
        bottom_margin = max(14, round(tile_size * 1.25))

        for index, alert in enumerate(self.active):
            label = alert.text
            if alert.duplicate_count > 1:
                label += f" x{alert.duplicate_count}"
            rendered = font.render(label, True, alert.color)
            shadow = font.render(label, True, (0, 0, 0))
            target_y = height - bottom_margin - card_h - (len(self.active) - 1 - index) * (card_h + gap)
            if alert.visual_y is None:
                alert.visual_y = float(target_y)
            else:
                blend = min(1.0, self.frame_dt * 12.0)
                alert.visual_y += (target_y - alert.visual_y) * blend

            alpha = 255
            slide = 0.0
            if alert.forced_out:
                progress = min(1.0, alert.exit_age / max(0.001, self.config.ALERT_OUT_DURATION))
                alpha = round(255 * (1.0 - progress))
                slide = -14.0 * progress
            elif alert.age < self.config.ALERT_IN_DURATION:
                progress = alert.age / max(0.001, self.config.ALERT_IN_DURATION)
                eased = 1.0 - (1.0 - progress) ** 3
                alpha = round(255 * eased)
                slide = card_h * (1.0 - eased)
            elif alert.age >= self.config.ALERT_IN_DURATION + self.config.ALERT_DURATION:
                progress = (
                    alert.age - self.config.ALERT_IN_DURATION - self.config.ALERT_DURATION
                ) / max(0.001, self.config.ALERT_OUT_DURATION)
                alpha = round(255 * (1.0 - min(1.0, progress)))
                slide = -14.0 * min(1.0, progress)

            rendered.set_alpha(alpha)
            shadow.set_alpha(round(alpha * 0.75))
            x = (width - rendered.get_width()) // 2
            y = round(alert.visual_y + slide)
            surface.blit(shadow, (x + 2, y + 2))
            surface.blit(rendered, (x, y))

        if self.center_active is not None:
            self._draw_center_alert(surface, tile_size, width, height)

    def _draw_center_alert(
        self,
        surface: pygame.Surface,
        tile_size: int,
        width: int,
        height: int,
    ) -> None:
        alert = self.center_active
        if alert is None:
            return
        label = alert.text
        if alert.duplicate_count > 1:
            label += f" x{alert.duplicate_count}"

        font_size = self._font_size(tile_size, important=True)
        max_width = max(180, width - 36)
        font = pygame.font.SysFont("Arial", font_size, bold=True)
        while font_size > 18 and font.size(label)[0] + 112 > max_width:
            font_size -= 2
            font = pygame.font.SysFont("Arial", font_size, bold=True)

        text = font.render(label, True, alert.color)
        shadow = font.render(label, True, (0, 0, 0))
        card_w = min(max_width, text.get_width() + 4)
        card_h = text.get_height() + 4
        in_duration = max(0.001, self.config.ALERT_IN_DURATION)
        out_duration = max(0.001, self.config.ALERT_OUT_DURATION)
        if alert.age < in_duration:
            progress = alert.age / in_duration
            eased = 1.0 - (1.0 - progress) ** 3
            alpha = round(255 * eased)
            scale = 0.82 + 0.18 * eased + 0.035 * (1.0 - progress) * progress * 4
        elif alert.age >= in_duration + self.config.ALERT_DURATION:
            progress = min(1.0, (alert.age - in_duration - self.config.ALERT_DURATION) / out_duration)
            alpha = round(255 * (1.0 - progress))
            scale = 1.0 - 0.08 * progress
        else:
            alpha = 255
            scale = 1.0

        card = pygame.Surface((card_w, card_h), pygame.SRCALPHA)
        card.blit(shadow, (3, 3))
        card.blit(text, (1, 1))

        scaled_size = (max(1, round(card_w * scale)), max(1, round(card_h * scale)))
        scaled = pygame.transform.smoothscale(card, scaled_size)
        scaled.set_alpha(alpha)
        x = (width - scaled_size[0]) // 2
        y = (height - scaled_size[1]) // 2
        surface.blit(scaled, (x, y))

    @staticmethod
    def _font_size(tile_size: int, important: bool) -> int:
        """Give center-stage important alerts a modestly stronger type size."""
        if important:
            return max(22, min(44, round(tile_size * 1.82)))
        return max(14, min(26, round(tile_size * 0.98)))
