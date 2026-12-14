from pathlib import Path
import runpy
import subprocess
import unittest
from unittest.mock import patch

VIDEO = Path(__file__).resolve().parents[1] / 'scripts/erhai-video.py'
video = runpy.run_path(str(VIDEO))
FRAME = '0, 0, 0, 1, 16, ' + 'a' * 32 + '\n'


class VideoTest(unittest.TestCase):
    def setUp(self):
        # Simulated frame counts must not look like device evidence in CI.
        output = patch('builtins.print')
        output.start()
        self.addCleanup(output.stop)

    def test_empty_or_bad_frames(self):
        for data in ('# metadata only', '0, broken'):
            with self.assertRaises(ValueError):
                video['hashes'](data)

    def test_explicit_decoders_and_order(self):
        with patch('subprocess.run', return_value=subprocess.CompletedProcess([], 0, FRAME)) as run:
            video['verify'](VIDEO, 'hevc', 'p010le')
            soft, hard = [call.args[0] for call in run.call_args_list]
            self.assertIn('hevc', soft)
            self.assertLess(hard.index('hevc_v4l2m2m'), hard.index('-i'))
            self.assertIn('p010le', hard)

    def test_different_or_missing_frames(self):
        for other in (FRAME.replace('a', 'b'), FRAME * 2):
            with patch('subprocess.run', side_effect=[
                    subprocess.CompletedProcess([], 0, FRAME),
                    subprocess.CompletedProcess([], 0, other)]), self.assertRaises(ValueError):
                video['verify'](VIDEO, 'h264', 'nv12')

    def test_gst_forces_hardware(self):
        with patch('subprocess.run', return_value=subprocess.CompletedProcess(
                [], 0, 'last-message = chain   42 bytes')) as run, patch.object(Path, 'open'):
            video['gst'](Path('example ! name.mp4'), 'hevc')
            cmd = run.call_args.args[0]
            self.assertIn('v4l2h265dec', cmd)
            self.assertIn('qtdemux', cmd)
            self.assertNotIn('decodebin', cmd)

    def test_va_elements_and_sink(self):
        for codec, element in [('h264', 'vah264dec'), ('hevc', 'vah265dec'), ('vp9', 'vavp9dec')]:
            with patch.object(Path, 'open'), patch('subprocess.run', return_value=subprocess.CompletedProcess(
                    [], 0, 'last-message = chain   42 bytes')) as run:
                video['gst'](VIDEO.with_suffix('.mkv'), codec, va=True)
                cmd = run.call_args.args[0]
                self.assertEqual(cmd[:2], ['erhai-gst-va', 'gst-launch-1.0'])
                self.assertIn(element, cmd)
                self.assertNotIn('decodebin', cmd)

    def test_no_buffer_or_av1(self):
        with patch.object(Path, 'open'), patch('subprocess.run', return_value=subprocess.CompletedProcess([], 0, 'EOS')) as run:
            for codec in ('av1', 'vp9'):
                with self.assertRaises(ValueError):
                    video['gst'](VIDEO.with_suffix('.mkv'), codec, va=True)
            self.assertEqual(run.call_count, 1)

    def test_encoder_requires_complete_software_decode(self):
        for codec in ('h264', 'hevc'):
            with patch('subprocess.run', return_value=subprocess.CompletedProcess(
                    [], 0, FRAME * 60)) as run:
                video['encode'](codec, '/dev/dri/renderD129')
                enc, dec = run.call_args_list
                self.assertIn(codec + '_vaapi', enc.args[0])
                self.assertIn('/dev/dri/renderD129', enc.args[0])
                self.assertEqual(enc.kwargs['env']['LIBVA_DRIVER_NAME'], 'v4l2')
                self.assertIn(codec, dec.args[0])
            with patch('subprocess.run', return_value=subprocess.CompletedProcess(
                    [], 0, FRAME * 59)), self.assertRaises(ValueError):
                video['encode'](codec, '/dev/dri/renderD129')
