from queue import Queue
import unittest
from unittest.mock import patch

import numpy as np

from engine import FRAME, LiveSession


class SentenceContinuityTests(unittest.TestCase):
    def listen(self, transcripts, runs):
        class Recognizer:
            def recognize(self, _audio, _overlap):
                return next(transcripts)

            def translate(self, sentence):
                return sentence

        def source(_stop, ready):
            ready()
            for count, speech in runs:
                frame = np.full(FRAME, int(speech), dtype=np.int16)
                for _ in range(count):
                    yield frame

        events = Queue()
        with patch("engine.webrtcvad.Vad") as vad:
            vad.return_value.is_speech.side_effect = lambda data, _rate: data[0] != 0
            LiveSession(Recognizer(), source, lambda *event: events.put(event)).start()
            collected = []
            while True:
                kind, value = events.get(timeout=5)
                if kind == "done":
                    return collected
                if kind in ("warning", "error"):
                    self.fail(value)
                if kind in ("caption", "draft_caption"):
                    collected.append((kind, value[1]))

    def test_short_pause_joins_the_same_sentence(self):
        collected = self.listen(
            iter(("If your graphics card has enough memory.", "We can keep the model on the GPU.",
                  "The next slide shows the benchmark.")),
            ((45, True), (35, False), (45, True), (65, False), (45, True)),
        )
        self.assertEqual([text for kind, text in collected if kind == "caption"], [
            "If your graphics card has enough memory, we can keep the model on the GPU.",
            "The next slide shows the benchmark.",
        ])
        self.assertEqual(collected[0], ("draft_caption", "If your graphics card has enough memory."))

    def test_forced_audio_cut_keeps_the_sentence_open_until_stop(self):
        collected = self.listen(
            iter(("Once the model is ready. We can keep it on the GPU and avoid...",
                  "Copying data back and forth.")),
            ((350, True),),
        )
        self.assertEqual([text for kind, text in collected if kind == "caption"], [
            "Once the model is ready, we can keep it on the GPU and avoid copying data back and forth.",
        ])


if __name__ == "__main__":
    unittest.main()
