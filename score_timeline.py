"""Sample-time to musical-beat conversion shared by score exporters."""
from __future__ import annotations

from bisect import bisect_right
from dataclasses import dataclass
import math
from typing import Any, Iterable


@dataclass(frozen=True)
class TempoPoint:
    sample: int
    bpm: float
    beat: float


class SampleTempoTimeline:
    """Convert the canonical sample timeline through a piecewise tempo map.

    ``startSample`` identifies the sample at which a tempo starts. Beat
    positions are cumulative quarter-note beats, so MIDI ticks and MusicXML
    measure positions can be derived from the same timing model.
    """

    def __init__(self, sample_rate: int | float, tempo_changes: Iterable[Any] | None,
                 fallback_bpm: int | float | None = 120):
        self.sample_rate = max(1.0, float(sample_rate or 44100))
        fallback = self._valid_bpm(fallback_bpm) or 120.0
        raw: list[tuple[int, float, int]] = []
        for order, change in enumerate(tempo_changes or ()):
            sample = self._value(change, "startSample", "start_sample")
            bpm = self._value(change, "bpm")
            try:
                sample = max(0, int(round(float(sample))))
                bpm = self._valid_bpm(bpm)
            except (TypeError, ValueError, OverflowError):
                continue
            if bpm is not None:
                raw.append((sample, bpm, order))

        # Last change at a shared sample wins, matching the editor's tempo map.
        by_sample: dict[int, tuple[float, int]] = {}
        for sample, bpm, order in sorted(raw, key=lambda item: (item[0], item[2])):
            by_sample[sample] = (bpm, order)
        if 0 not in by_sample:
            by_sample[0] = (fallback, -1)

        points: list[TempoPoint] = []
        beat = 0.0
        previous_sample = 0
        previous_bpm = by_sample[0][0]
        for sample in sorted(by_sample):
            bpm = by_sample[sample][0]
            if points:
                beat += (sample - previous_sample) / self.sample_rate * previous_bpm / 60.0
            points.append(TempoPoint(sample=sample, bpm=bpm, beat=beat))
            previous_sample, previous_bpm = sample, bpm
        self.points = tuple(points)
        self._samples = tuple(point.sample for point in points)

    @staticmethod
    def _value(item: Any, *names: str) -> Any:
        for name in names:
            if isinstance(item, dict) and name in item:
                return item[name]
            if hasattr(item, name):
                return getattr(item, name)
        return None

    @staticmethod
    def _valid_bpm(value: Any) -> float | None:
        try:
            bpm = float(value)
        except (TypeError, ValueError, OverflowError):
            return None
        return bpm if math.isfinite(bpm) and 20.0 <= bpm <= 400.0 else None

    def sample_to_beats(self, sample: int | float) -> float:
        try:
            value = max(0.0, float(sample))
        except (TypeError, ValueError, OverflowError):
            value = 0.0
        index = max(0, bisect_right(self._samples, value) - 1)
        point = self.points[index]
        return point.beat + (value - point.sample) / self.sample_rate * point.bpm / 60.0

    def beats_between(self, start_sample: int | float, end_sample: int | float) -> float:
        return self.sample_to_beats(end_sample) - self.sample_to_beats(start_sample)

    def beats_to_sample(self, beat: float) -> int:
        value = max(0.0, float(beat))
        index = max(0, bisect_right([point.beat for point in self.points], value) - 1)
        point = self.points[index]
        return round(point.sample + (value-point.beat)*self.sample_rate*60/point.bpm)

