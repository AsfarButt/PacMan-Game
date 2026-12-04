"""Small chunk-based loop player with live playback-rate changes."""

from __future__ import annotations

from array import array
from pathlib import Path
import sys
import wave

import pygame

from engine.config import GameConfig


class AdaptiveMusic:
    """Loop a WAV through one mixer channel and adapt its playback rate."""

    def __init__(self, config: GameConfig, track_path: Path | None = None) -> None:
        self.config = config
        self.track_path = track_path or Path(__file__).resolve().parents[1] / "assets" / "music" / "chiptune-loop.wav"
        self.playback_rate = 1.0
        self.muted = False
        self.available = False
        self._paused = False
        self._started = False
        self._cursor = 0.0
        self._source_rate = 0
        self._source_channels = 0
        self._output_rate = 0
        self._output_channels = 0
        self._source_frames: array | None = None
        self._chunk_frames = 0
        self._channel: pygame.mixer.Channel | None = None
        self._active_sound: pygame.mixer.Sound | None = None
        self._queued_sound: pygame.mixer.Sound | None = None

        if not config.MUSIC_ENABLED:
            return
        self._load_track()

    @property
    def is_playing_enabled(self) -> bool:
        return self.available and not self.muted

    def _load_track(self) -> None:
        try:
            mixer_info = pygame.mixer.get_init()
            if mixer_info is None:
                raise RuntimeError("Pygame mixer is unavailable")
            self._output_rate, output_format, self._output_channels = mixer_info
            if output_format != -16:
                raise RuntimeError(f"Expected signed 16-bit mixer output, got {output_format}")

            with wave.open(str(self.track_path), "rb") as wav:
                if wav.getsampwidth() != 2 or wav.getcomptype() != "NONE":
                    raise RuntimeError("Music WAV must be uncompressed 16-bit PCM")
                self._source_rate = wav.getframerate()
                self._source_channels = wav.getnchannels()
                pcm = array("h")
                pcm.frombytes(wav.readframes(wav.getnframes()))
            if sys.byteorder != "little":
                pcm.byteswap()
            if self._source_channels not in (1, 2) or self._output_channels not in (1, 2):
                raise RuntimeError("Music player supports mono or stereo tracks")
            self._source_frames = pcm
            self._chunk_frames = max(256, round(self._output_rate * self.config.MUSIC_CHUNK_SECONDS))
            self._channel = pygame.mixer.Channel(0)
            self._channel.set_volume(self.config.MUSIC_VOLUME)
            self.available = len(pcm) >= self._source_channels
            if self.available:
                print(f"[music] Loaded {self.track_path.name}; press U to mute.")
        except (OSError, RuntimeError, wave.Error) as exc:
            print(f"Music unavailable: {exc}")

    def adjust_for_difficulty(self, direction: str) -> None:
        if direction == "decreased":
            self.playback_rate *= self.config.MUSIC_DIFFICULTY_SLOW_MULTIPLIER
        elif direction == "increased":
            self.playback_rate *= self.config.MUSIC_DIFFICULTY_SPEED_MULTIPLIER
        self.playback_rate = min(
            self.config.MUSIC_MAX_PLAYBACK_RATE,
            max(self.config.MUSIC_MIN_PLAYBACK_RATE, self.playback_rate),
        )

    def toggle_mute(self) -> bool:
        self.muted = not self.muted
        if self._channel is not None:
            self._channel.set_volume(0.0 if self.muted else self.config.MUSIC_VOLUME)
        return self.muted

    def restart(self) -> None:
        """Start the next game at the track's beginning and normal pace."""
        if self._channel is not None:
            self._channel.stop()
        self.playback_rate = 1.0
        self._cursor = 0.0
        self._started = False
        self._paused = False
        self._active_sound = None
        self._queued_sound = None

    def stop(self) -> None:
        if self._channel is not None:
            self._channel.stop()
        self._started = False
        self._active_sound = None
        self._queued_sound = None

    def update(self, paused: bool = False) -> None:
        """Keep one short chunk queued; changes take effect at a chunk boundary."""
        if not self.available or self._channel is None:
            return
        if paused:
            if self._started and not self._paused:
                self._channel.pause()
                self._paused = True
            return
        if self._paused:
            self._channel.unpause()
            self._paused = False

        if not self._channel.get_busy():
            self._active_sound = self._make_chunk()
            self._channel.play(self._active_sound)
            self._started = True
            self._queued_sound = None
        if self._channel.get_queue() is None:
            self._queued_sound = self._make_chunk()
            self._channel.queue(self._queued_sound)

    def _make_chunk(self) -> pygame.mixer.Sound:
        assert self._source_frames is not None
        source_frame_count = len(self._source_frames) // self._source_channels
        source_step = self._source_rate / self._output_rate * self.playback_rate
        output = array("h")
        for output_frame in range(self._chunk_frames):
            source_pos = (self._cursor + output_frame * source_step) % source_frame_count
            left_index = int(source_pos)
            right_index = (left_index + 1) % source_frame_count
            fraction = source_pos - left_index
            if self._source_channels == 1:
                left = self._source_frames[left_index]
                right = self._source_frames[right_index]
                value = max(-32768, min(32767, round(left + (right - left) * fraction)))
                if self._output_channels == 1:
                    output.append(value)
                else:
                    output.extend((value, value))
            else:
                values = []
                for channel in range(self._source_channels):
                    left = self._source_frames[left_index * 2 + channel]
                    right = self._source_frames[right_index * 2 + channel]
                    values.append(round(left + (right - left) * fraction))
                if self._output_channels == 1:
                    output.append(max(-32768, min(32767, round(sum(values) / len(values)))))
                else:
                    output.extend(max(-32768, min(32767, value)) for value in values)
        self._cursor = (self._cursor + self._chunk_frames * source_step) % source_frame_count
        if sys.byteorder != "little":
            output.byteswap()
        return pygame.mixer.Sound(buffer=output.tobytes())
