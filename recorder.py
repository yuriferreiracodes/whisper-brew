"""Capture one mono recording at a time for Whisper."""

import numpy as np

SAMPLE_RATE = 16_000
MIN_SAMPLES = int(SAMPLE_RATE * 0.3)


class Recorder:
    def __init__(self, stream_factory):
        self._stream_factory = stream_factory
        self._stream = None
        self._frames = []

    def start(self):
        if self._stream is not None:
            raise RuntimeError("Recording already in progress")

        frames = []
        stream = self._stream_factory(
            samplerate=SAMPLE_RATE,
            channels=1,
            dtype="float32",
            callback=lambda data, *_: frames.append(data.copy()),
        )
        try:
            stream.start()
        except Exception:
            stream.close()
            raise
        self._stream = stream
        self._frames = frames

    def stop(self):
        """Return mono audio, or None for an empty recording or short tap."""
        stream = self._stream
        if stream is None:
            return None
        frames = self._frames
        self._stream = None
        self._frames = []
        try:
            stream.stop()
        finally:
            stream.close()

        if not frames:
            return None
        audio = np.concatenate(frames)[:, 0]
        return audio if len(audio) >= MIN_SAMPLES else None
