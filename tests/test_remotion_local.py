import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from video_editor import remotion

class RemotionCommandTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        (self.root / 'node_modules/remotion').mkdir(parents=True)
        (self.root / 'node_modules/remotion/package.json').write_text('{}')
        (self.root / 'renderer.json').write_text('{"id":"remotion-local","status":"installed"}')
        self.args = SimpleNamespace(action='render',composition='D4vnci',out=self.root / 'draft.mp4',frames=None)
        for target, value in [('PROJECT', self.root), ('shutil.which', lambda _: '/usr/bin/node'),
                ('load_registry', lambda: {}), ('available_capabilities', lambda _: ([{'id':'ffmpeg'},{'id':'remotion-video'}], []))]:
            item = patch('video_editor.remotion.' + target, value)
            item.start()
            self.addCleanup(item.stop)

    @patch('video_editor.remotion.subprocess.run')
    def test_preserves_existing_output(self, run):
        self.args.out.touch()
        with self.assertRaises(ValueError):
            remotion.run_local(self.args)
        run.assert_not_called()

    @patch('video_editor.remotion.subprocess.run')
    def test_full_render_preserves_single_argument(self, run):
        self.args.out=self.root / 'a new cut.mp4'
        run.return_value.returncode = 0
        remotion.run_local(self.args)
        run.assert_called_once_with(['/usr/bin/node', 'render.cjs', 'render', 'D4vnci', str(self.args.out)],cwd=self.root)

    @patch('video_editor.remotion.subprocess.run')
    def test_blocked_renderer_is_not_used(self, run):
        (self.root / 'renderer.json').write_text('{"id":"remotion-local","status":"blocked"}')
        with self.assertRaises(ValueError):
            remotion.run_local(self.args)
        run.assert_not_called()
