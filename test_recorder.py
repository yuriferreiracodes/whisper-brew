import unittest
from unittest.mock import Mock

import numpy as np

from recorder import Recorder, SAMPLE_RATE


class RecorderTests(unittest.TestCase):
    def setUp(self):
        self.factory = Mock()
        self.recorder = Recorder(self.factory)

    def feed(self, samples):
        self.factory.call_args.kwargs["callback"](samples, len(samples), None, None)

    def test_copies_input_and_joins_mono_frames(self):
        self.recorder.start()
        data = np.ones((2400, 1), dtype=np.float32)
        self.feed(data)
        data.fill(0)
        self.feed(data)
        audio = self.recorder.stop()
        self.assertEqual(audio.shape, (4800,))
        np.testing.assert_array_equal(audio[:2400], 1)
        np.testing.assert_array_equal(audio[2400:], 0)
        self.factory.return_value.close.assert_called_once()

    def test_discards_empty_and_short_recordings(self):
        self.recorder.start()
        self.assertIsNone(self.recorder.stop())
        self.recorder.start()
        self.feed(np.zeros((4799, 1), dtype=np.float32))
        self.assertIsNone(self.recorder.stop())

    def test_closes_stream_and_can_retry_after_failure(self):
        for operation in ("start", "stop", "close"):
            with self.subTest(operation=operation):
                stream = Mock()
                self.factory.return_value = stream
                getattr(stream, operation).side_effect = OSError("Device disconnected")
                with self.assertRaises(OSError):
                    self.recorder.start()
                    self.recorder.stop()
                stream.close.assert_called_once()

                self.factory.return_value = Mock()
                self.recorder.start()
                self.feed(np.ones((SAMPLE_RATE, 1), dtype=np.float32))
                self.assertEqual(len(self.recorder.stop()), SAMPLE_RATE)
