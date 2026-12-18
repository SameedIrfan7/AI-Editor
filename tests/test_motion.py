import unittest

from PIL import Image, ImageDraw
from video_editor.motion import NAMES, picture, validate_effects


class MotionTests(unittest.TestCase):
    def test_all_presets_animate_in_both_orientations(self):
        self.assertEqual(len(set(NAMES)), 15)
        for size in [(180, 100), (100, 180)]:
            source = Image.new('RGB', size, '#10325a')
            ImageDraw.Draw(source).ellipse((12, 18, 85, 94), fill='#f0b374')
            outputs = set()
            for name in NAMES:
                with self.subTest(name=name, size=size):
                    fx = dict(name=name, text='Motion test')
                    frames = [picture(source, fx, t) for t in (0,.23,.43,.61,.84,1)]
                    self.assertTrue(all(f.size == size for f in frames))
                    signature = tuple(f.tobytes() for f in frames)
                    self.assertGreater(len(set(signature)), 2)
                    outputs.add(signature)
            self.assertEqual(len(outputs), len(NAMES))

    def test_motion_validation(self):
        effect = dict(name='Aura pill', at=10, length=60, text='Test')
        plan = dict(duration_frames=100, width=320, height=180, motion_effects=[effect])
        validate_effects(plan)
        for change in [dict(length=1), dict(text=''), dict(name='unknown'), dict(at=41),
                       dict(at=-1), dict(length=True), dict(text='Hi\nthere')]:
            with self.assertRaises(ValueError):
                validate_effects(dict(plan, motion_effects=[dict(effect, **change)]))
        with self.assertRaisesRegex(ValueError, 'other motion'):
            validate_effects(dict(plan, motion_effects=[effect, effect]))
