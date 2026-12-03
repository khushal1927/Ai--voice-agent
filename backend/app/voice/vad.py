"""Voice Activity Detection (VAD) and adaptive endpointing utilities."""

import math
import struct
from dataclasses import dataclass


@dataclass(slots=True)
class VADConfig:
    """Tunable thresholds for speech onset (barge-in) and endpointing silence."""

    sample_rate: int = 16000
    speech_rms_threshold: float = 450.0
    silence_hangover_ms: int = 400
    extended_hangover_ms: int = 850
    onset_frames_required: int = 2


@dataclass(slots=True)
class VADDecision:
    """Output emitted for each processed PCM16 audio frame."""

    is_speech: bool
    rms: float
    speech_started: bool = False
    speech_ended: bool = False


def pcm16_rms(frame_bytes: bytes) -> float:
    """Compute root-mean-square amplitude of little-endian 16-bit PCM audio."""
    sample_count = len(frame_bytes) // 2
    if sample_count == 0:
        return 0.0
    samples = struct.unpack(f"<{sample_count}h", frame_bytes[: sample_count * 2])
    mean_square = sum(s * s for s in samples) / sample_count
    return math.sqrt(mean_square)


class VoiceActivityDetector:
    """Stateful energy-based VAD with adaptive endpointing hangover."""

    def __init__(self, config: VADConfig | None = None) -> None:
        self.config = config or VADConfig()
        self._in_speech = False
        self._consecutive_speech_frames = 0
        self._silence_ms = 0.0

    def reset(self) -> None:
        """Reset detector state between turns."""
        self._in_speech = False
        self._consecutive_speech_frames = 0
        self._silence_ms = 0.0

    def process_frame(
        self,
        frame_bytes: bytes,
        *,
        extend_hangover: bool = False,
    ) -> VADDecision:
        """Evaluate one PCM16 frame and report speech onset or endpointing."""
        sample_count = len(frame_bytes) // 2
        if sample_count == 0:
            return VADDecision(is_speech=False, rms=0.0)

        frame_ms = (sample_count / self.config.sample_rate) * 1000.0
        rms = pcm16_rms(frame_bytes)
        is_speech = rms >= self.config.speech_rms_threshold

        if is_speech:
            self._silence_ms = 0.0
            self._consecutive_speech_frames += 1
            if not self._in_speech and self._consecutive_speech_frames >= (
                self.config.onset_frames_required
            ):
                self._in_speech = True
                return VADDecision(is_speech=True, rms=rms, speech_started=True)
            return VADDecision(is_speech=True, rms=rms)

        self._consecutive_speech_frames = 0
        if self._in_speech:
            self._silence_ms += frame_ms
            target_hangover = (
                self.config.extended_hangover_ms
                if extend_hangover
                else self.config.silence_hangover_ms
            )
            if self._silence_ms >= target_hangover:
                self.reset()
                return VADDecision(is_speech=False, rms=rms, speech_ended=True)

        return VADDecision(is_speech=False, rms=rms)
