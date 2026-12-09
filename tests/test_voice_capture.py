import unittest
from contextlib import nullcontext
from unittest.mock import MagicMock, Mock

from bjds.voice.__main__ import FRAME_SIZE, InputOverflowError, LocalAudio


class CaptureTests(unittest.TestCase):
    def make_audio(self, speech_frames, overflow=False):
        audio = LocalAudio.__new__(LocalAudio)
        audio.device = Mock()
        audio.np = Mock()
        audio.torch = Mock()
        audio.detector = Mock()
        audio.detector.side_effect = [
            Mock(**{"item.return_value": probability}) for probability in speech_frames
        ]
        frame = MagicMock()
        stream = Mock()
        stream.read.return_value = (frame, overflow)
        audio.device.InputStream.return_value = nullcontext(stream)
        return audio, stream, frame

    def test_capture_stops_after_speech_and_a_pause(self):
        audio, stream, frame = self.make_audio([0.1, 0.9] + [0.1] * 16)

        self.assertIs(audio.capture(), audio.np.concatenate.return_value)
        self.assertEqual(stream.read.call_count, 18)
        stream.read.assert_called_with(FRAME_SIZE)
        audio.detector.reset_states.assert_called_once()
        audio.np.concatenate.assert_called_once_with([frame] * 18)

    def test_capture_discards_silence(self):
        audio, stream, _ = self.make_audio([0.1] * 62)

        self.assertIsNone(audio.capture())
        self.assertEqual(stream.read.call_count, 62)
        audio.np.concatenate.assert_not_called()

    def test_capture_discards_an_overflow(self):
        audio, stream, _ = self.make_audio([], overflow=True)

        with self.assertRaises(InputOverflowError):
            audio.capture()
        stream.read.assert_called_once_with(FRAME_SIZE)
        audio.detector.assert_not_called()

    def test_unfinished_speech_at_time_limit_is_discarded(self):
        audio, stream, _ = self.make_audio([0.9] * 187)

        self.assertIsNone(audio.capture())
        self.assertEqual(stream.read.call_count, 187)

    def test_overflow_after_speech_has_started_is_reported(self):
        audio, stream, frame = self.make_audio([0.9])
        stream.read.side_effect = [(frame, False), (frame, True)]

        with self.assertRaises(InputOverflowError):
            audio.capture()


if __name__ == "__main__":
    unittest.main()


def test_on_windows_without_a_piper_voice_the_built_in_windows_speech_says_the_advice(monkeypatch):
    import subprocess
    import types
    from bjds.voice import __main__ as voice_main
    calls = []

    def run(cmd, **kw):
        calls.append((cmd, kw.get("input")))
        if "piper" in cmd:
            raise subprocess.CalledProcessError(1, cmd)
        return types.SimpleNamespace(returncode=0)
    monkeypatch.setattr(voice_main.sys, "platform", "win32")
    monkeypatch.setattr(voice_main.subprocess, "run", run)
    voice_main.LocalAudio.speak(types.SimpleNamespace(piper_model="missing.onnx"), "Stand.")
    cmd, said = calls[-1]
    assert cmd[0] == "powershell" and "System.Speech" in " ".join(cmd) and said == "Stand."
