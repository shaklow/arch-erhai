from pathlib import Path
import runpy
import subprocess
import unittest
from unittest.mock import patch

VIDEO = Path(__file__).resolve().parents[1] / 'packages/erhai-overrides/video.py'
video = runpy.run_path(str(VIDEO))
FRAME = '0, 0, 0, 1, 16, ' + 'a' * 32 + '\n'


class VideoTest(unittest.TestCase):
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
        with patch('subprocess.run') as run, patch.object(Path, 'open'):
            video['gst'](Path('example ! name.mp4'), 'hevc')
            cmd = run.call_args.args[0]
            self.assertIn('v4l2h265dec', cmd)
            self.assertIn('qtdemux', cmd)
            self.assertNotIn('decodebin', cmd)
