from array import array
import copy
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
from http.server import ThreadingHTTPServer
from threading import Thread
from urllib.error import HTTPError
from urllib.request import Request, urlopen
import unittest
from unittest.mock import patch

from video_editor import filmcraft
from video_editor.media import display_size, inspect, probe
from video_editor.plan import validate
from video_editor.review import ReviewWorkspace, handler_for

ROOT = Path(__file__).resolve().parents[1]


def ffmpeg(*args):
    subprocess.run(['ffmpeg', '-v', 'error', '-nostdin', *map(str, args)], check=True)


def tone_level(path, start, duration, frequency):
    samples = array('h')
    samples.frombytes(subprocess.check_output([
        'ffmpeg', '-v', 'error', '-nostdin', '-ss', str(start), '-t', str(duration),
        '-i', str(path), '-vn', '-ac', '1', '-ar', '48000', '-f', 's16le', '-',
    ]))
    count = len(samples)
    real = sum(sample * math.cos(2 * math.pi * frequency * index / 48000)
               for index, sample in enumerate(samples))
    imaginary = sum(sample * math.sin(2 * math.pi * frequency * index / 48000)
                    for index, sample in enumerate(samples))
    return 2 * math.hypot(real, imaginary) / max(count, 1) / 32768


class EditorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temporary = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temporary.cleanup)
        cls.root = Path(cls.temporary.name)
        cls.raw = cls.root / 'raw'
        cls.raw.mkdir()
        horizontal = cls.root / 'horizontal.mp4'
        cls.first = cls.raw / '01-rotated.mp4'
        cls.second = cls.raw / '02-silent.mp4'
        cls.audio = cls.raw / '03-audio.wav'
        ffmpeg('-f', 'lavfi', '-i', 'testsrc2=size=320x180:rate=24',
               '-f', 'lavfi', '-i', 'sine=frequency=550:sample_rate=48000',
               '-t', '2', '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-c:a', 'aac', horizontal)
        ffmpeg('-display_rotation', '90', '-i', horizontal, '-c', 'copy', cls.first)
        ffmpeg('-f', 'lavfi', '-i', 'smptebars=size=160x280:rate=30000/1001',
               '-t', '2', '-c:v', 'libx264', '-pix_fmt', 'yuv420p', cls.second)
        ffmpeg('-f', 'lavfi', '-i', 'sine=frequency=440', '-t', '1', cls.audio)
        os.utime(cls.first, (1000, 1000))
        os.utime(cls.second, (2000, 2000))
        cls.registry = cls.root / 'video-registry.json'
        cls.registry.write_text(json.dumps({
            'schema_version': 1,
            'entries': [],
            'capabilities': [
                {'id': 'ffmpeg', 'kind': 'renderer', 'status': 'installed',
                 'version': 'system', 'command': 'ffmpeg',
                 'supported_operations': ['local cuts', 'audio'], 'prerequisites': []},
                *[
                    {'id': skill, 'kind': 'skill', 'status': 'installed',
                     'version': 'workspace', 'skill_path': str(ROOT / 'skills' / skill),
                     'supported_operations': ['editing'], 'prerequisites': []}
                    for skill in ('plan-editorial-cut', 'design-video-graphics',
                                  'design-video-sound', 'verify-media-delivery')
                ],
            ],
        }), encoding='utf-8')
        cls.draft = cls.root / 'draft'
        cls.vlog('edit', '--media', cls.raw, '--out', cls.draft, '--no-transcription', '--offline-heuristic')
        cls.plan = json.loads((cls.draft / 'edit-plan.json').read_text())

    @classmethod
    def vlog(cls, *args):
        env = {**os.environ, 'VIDEO_TOOLKIT_REGISTRY': str(cls.registry)}
        result = subprocess.run([ROOT / 'vlog', '--cache', cls.root / 'cache', *map(str, args)],
                                capture_output=True, text=True, env=env)
        if result.returncode:
            raise AssertionError(result.stdout + result.stderr)
        return result.stdout

    def test_probe_and_render_rotated_mixed_inputs(self):
        first, second = self.plan['sources']
        self.assertEqual(display_size(first), (180, 320))
        self.assertEqual(first['video']['avg_frame_rate'], '24/1')
        self.assertEqual(second['video']['avg_frame_rate'], '30000/1001')
        self.assertIsNone(second['audio'])
        self.assertIsNone(inspect(self.audio, 'raw')['video'])
        video, audio = probe(self.draft / 'preview.mp4')['streams']
        self.assertEqual((video['width'], video['height']), (180, 320))
        self.assertEqual(int(video['nb_frames']), self.plan['duration_frames'])
        self.assertEqual(audio['codec_type'], 'audio')
        self.assertIn('03-audio.wav: excluded', (self.draft / 'review.md').read_text())
        self.assertEqual(self.plan['preflight']['status'], 'model-bypass-explicit')
        self.assertEqual(self.plan['preflight']['models_used'], [])

    def test_reopened_native_timeline(self):
        if not filmcraft.locate():
            self.skipTest('FilmCraft 0.6.0 unavailable')
        sequence = json.loads(subprocess.check_output(
            [filmcraft.locate(), '--project', self.draft / 'timeline.fcproj', 'inspect', 'sequence']))
        self.assertEqual([(c['startFrame'], c['durationFrames']) for c in sequence['video'][0]['items']],
                         [(e['at'], e['source_out'] - e['source_in']) for e in self.plan['timeline']])
        self.assertEqual(len(sequence['audio'][0]['items']), 1)

    def test_malformed_out_of_bounds_gap_and_path_substitution(self):
        for change in [{'source_out': 100000}, {'at': 1}, {'operation': 'shell'},
                       {'track': 'V7'}, {'source_id': ['bad']}, {'source_in': True}]:
            with self.subTest(change=change):
                plan = copy.deepcopy(self.plan)
                plan['timeline'][0].update(change)
                with self.assertRaises(ValueError):
                    validate(plan, self.plan['sources'])
        plan = copy.deepcopy(self.plan)
        plan['sources'][0]['path'] = str(self.audio)
        with self.assertRaises(ValueError):
            validate(plan, self.plan['sources'])

    def test_optional_avatar_and_ordinary_dry_run(self):
        destination = self.root / 'single'
        self.vlog('edit', '--media', self.second, '--avatar', self.first,
                  '--out', destination, '--dry-run', '--no-transcription', '--offline-heuristic')
        plan = json.loads((destination / 'edit-plan.json').read_text())
        self.assertEqual(len(plan['timeline']), 1)
        self.assertEqual(plan['timeline'][0]['source_id'], plan['sources'][0]['id'])
        self.assertFalse(plan['captions'])
        self.assertFalse((destination / 'preview.mp4').exists())

    def test_missing_editor_discovery(self):
        with patch('video_editor.filmcraft.shutil.which', return_value=None):
            self.assertIsNone(filmcraft.locate())

    def test_replay_without_editor(self):
        result = self.root / 'replay'
        self.vlog('render', '--plan', self.draft / 'edit-plan.json', '--out', result, '--no-editor')
        self.assertTrue((result / 'preview.mp4').exists())
        self.assertFalse((result / 'timeline.fcproj').exists())

    def test_render_sound_cue_is_mixed_at_frame_and_survives_filmcraft(self):
        cue = self.root / 'cue.wav'
        ffmpeg('-f', 'lavfi', '-i', 'sine=frequency=880:sample_rate=48000:duration=0.2',
               '-c:a', 'pcm_s16le', cue)
        result = self.root / 'cue-render'
        use_editor = bool(filmcraft.locate())
        arguments = ['render', '--plan', self.draft / 'edit-plan.json', '--out', result,
                     '--sound-cue', cue, '--sound-cue-frame', '30',
                     '--sound-cue-gain-db', '-18']
        if not use_editor:
            arguments.append('--no-editor')
        self.vlog(*arguments)
        preview = result / 'preview.mp4'
        self.assertGreater(tone_level(preview, 1.05, 0.1, 880), 0.003)
        self.assertLess(tone_level(preview, 0.1, 0.1, 880), 0.003)
        self.assertGreater(tone_level(preview, 0.3, 0.1, 550), 0.05)
        self.assertTrue((result / 'sound-cue.wav').exists())
        if use_editor:
            sequence = json.loads(subprocess.check_output(
                [filmcraft.locate(), '--project', result / 'timeline.fcproj', 'inspect', 'sequence']))
            cue_item = sequence['audio'][1]['items'][0]
            self.assertEqual((cue_item['startFrame'], cue_item['durationFrames']), (30, 6))
            level = next(effect for effect in cue_item['effects'] if effect['effect'] == 'volume')
            self.assertAlmostEqual(float(level['params']['level']['value'][6:-1]), -18, places=2)

    def test_local_cutaway_preserves_audio_and_filmcraft(self):
        plan = copy.deepcopy(self.plan)
        plan['timeline'].append(dict(track='V3', operation='local_broll', at=10,
            source_in=4, source_out=34, purpose='Local clip', source_id=plan['timeline'][1]['source_id']))
        path = self.root / 'cutaway.json'
        path.write_text(json.dumps(plan))
        out = self.root / 'cutaway'
        self.vlog('render', '--plan', path, '--out', out)
        for name in [self.draft, out]:
            self.assertTrue((name / 'preview.mp4').is_file())
        def audio(folder):
            return subprocess.check_output(['ffmpeg', '-v', 'error', '-i', str(folder / 'preview.mp4'),
                '-map', '0:a:0', '-c', 'copy', '-f', 'adts', '-'])
        self.assertEqual(audio(self.draft), audio(out))
        if filmcraft.locate():
            sequence = json.loads(subprocess.check_output([filmcraft.locate(), '--project',
                out / 'timeline.fcproj', 'inspect', 'sequence']))
            self.assertEqual(sequence['video'][2]['items'][0]['startFrame'], 10)
        plan['timeline'].append(dict(plan['timeline'][-1], at=20))
        with self.assertRaisesRegex(ValueError, 'overlap'):
            validate(plan, plan['sources'])

    def test_ducked_music_survives_replay(self):
        first, replay = self.root / 'music', self.root / 'music-replay'
        self.vlog('render', '--plan', self.draft / 'edit-plan.json', '--music', self.audio, '--out', first)
        self.vlog('render', '--plan', first / 'edit-plan.json', '--out', replay)
        for folder in (first, replay):
            stem = folder / 'music-bed.wav'
            self.assertGreater(tone_level(stem, 3.2, .2, 440), 1.5 * tone_level(stem, 1.2, .2, 440))
            if filmcraft.locate():
                self.assertTrue((folder / 'timeline.fcproj').is_file())

    def test_black_cutaway_repaired_with_archive(self):
        black = self.root / 'black.mp4'
        ffmpeg('-f', 'lavfi', '-i', 'color=c=black:s=160x280:r=30:d=2', black)
        source = inspect(black, 'raw')
        plan = copy.deepcopy(self.plan)
        plan['sources'].append(source)
        plan['timeline'].append(dict(track='V3', operation='local_broll', at=10,
            source_in=0, source_out=36, purpose='Bad local clip', source_id=source['id']))
        path = self.root / 'broken.json'
        path.write_text(json.dumps(plan))
        out = self.root / 'repaired'
        self.vlog('render', '--plan', path, '--out', out, '--auto-correct')
        self.assertTrue((out / 'before-correction' / 'preview.mp4').is_file())
        self.assertEqual(json.loads((out / 'edit-plan.json').read_text())['timeline'], self.plan['timeline'])
        self.assertAlmostEqual(tone_level(out / 'preview.mp4', .5, .1, 550),
                               tone_level(self.draft / 'preview.mp4', .5, .1, 550), places=4)
        self.assertTrue(black.is_file())

    def test_picture_moves_and_music_accents(self):
        from video_editor.rhythm import music_hits
        clicks = self.root / 'beats.wav'
        ffmpeg('-f', 'lavfi', '-i', 'aevalsrc=if(lt(mod(t\\,0.5)\\,0.05)\\,sin(2*PI*400*t)\\,0):d=3', clicks)
        hits = music_hits(clicks, 90)
        self.assertIn(15, hits)
        self.assertIn(30, hits)
        raw = self.root / 'montage'
        raw.mkdir()
        for name in ('smptebars', 'testsrc'):
            ffmpeg('-f', 'lavfi', '-i', f'{name}=size=320x180:rate=30',
                   '-t', '2.5', '-pix_fmt', 'yuv420p', raw / f'{name}.mp4')
        out = self.root / 'motion'
        self.vlog('edit', '--media', raw, '--offline-heuristic', '--no-transcription', '--smart-motion',
                  '--music', clicks, '--beat-sync', '--auto-correct', '--out', out)
        data = json.loads((out / 'edit-plan.json').read_text())
        self.assertIn('fade_out', data['picture_moves'][0]['effects'])
        self.assertIn('push', data['picture_moves'][0]['effects'])
        self.assertFalse((out / 'before-correction').exists())
        if filmcraft.locate():
            self.assertTrue((out / 'timeline.fcproj').exists(), (out / 'review.md').read_text())
        data['picture_moves'][0]['effects'] = ['invalid']
        with self.assertRaisesRegex(ValueError, 'picture move'):
            validate(data, data['sources'])

    def test_motion_replay_preserves_audio_and_editable_layers(self):
        out = self.root / 'motion-layer'
        self.vlog('render', '--plan', self.draft / 'edit-plan.json', '--out', out,
                  '--motion', 'Aura pill', '--motion-at', '15', '--motion-length', '45',
                  '--motion-text', 'In focus')
        plan = json.loads((out / 'edit-plan.json').read_text())
        self.assertEqual(plan['motion_effects'][0]['text'], 'In focus')
        self.assertEqual(plan['timeline'], self.plan['timeline'])
        def audio(folder):
            return subprocess.check_output(['ffmpeg', '-v', 'error', '-i', str(folder / 'preview.mp4'),
                '-map', '0:a:0', '-c', 'copy', '-f', 'adts', '-'])
        self.assertEqual(audio(out), audio(self.draft))
        self.assertTrue((out / 'motion' / '001.mp4').exists())
        self.assertNotEqual((out / 'review-frames/000037.jpg').read_bytes(),
                            (out / 'review-frames/000015.jpg').read_bytes())
        if filmcraft.locate():
            seq = json.loads(subprocess.check_output([filmcraft.locate(), '--project',
                out / 'timeline.fcproj', 'inspect', 'sequence']))
            clip = seq['video'][3]['items'][0]
            self.assertEqual((clip['startFrame'], clip['durationFrames']), (15, 45))

    def test_review_marks_prefixed_ffmpeg_freeze_diagnostics_needs_review(self):
        workspace = ReviewWorkspace(
            self.draft / 'edit-plan.json', self.root / 'quality-review', self.root / 'quality-cache',
            render_initial=False)
        revision = self.root / 'quality-review' / 'revisions' / '001'
        revision.mkdir(parents=True)
        (revision / 'review.md').write_text(
            '- lavfi.freezedetect.freeze_start: 0.000000\n'
            '- lavfi.freezedetect.freeze_end: 1.500000\n'
            '- lavfi.black_start: 2.000000\n'
            '- mean_volume: -16.0 dB\n',
            encoding='utf-8')
        workspace._commit_plan(copy.deepcopy(self.plan), revision)
        state = workspace.state()
        self.assertEqual(state['review_status'], 'Needs review')
        self.assertEqual(state['quality_flags'], [
            'freeze_start: 0.000000', 'black_start: 2.000000',
        ])
        self.assertEqual(state['audio_diagnostics'], ['mean_volume: -16.0 dB'])

    def test_local_review_adds_and_removes_mocked_stock_without_changing_original_audio(self):
        source_asset = self.second

        class MockProvider:
            def search(self, phrase, *, target_orientation, target_duration, limit):
                self.phrase = phrase
                self.candidate = {
                    'id': 808, 'page_url': 'https://www.pexels.com/video/808/',
                    'creator': 'Mock Creator', 'creator_url': 'https://www.pexels.com/@mock',
                    'license_url': 'https://www.pexels.com/license/', 'duration': 2.0,
                    'width': 160, 'height': 280, 'orientation': 'portrait', 'score': 0.9,
                    'download_url': 'https://videos.pexels.com/mock.mp4', 'query': phrase,
                    'thumbnail_url': 'https://images.pexels.com/photos/808/preview.jpeg',
                }
                return [self.candidate]

            def download_selected(self, candidate_id, destination, *, cancelled=None):
                if candidate_id != self.candidate['id']:
                    raise AssertionError('Only the selected asset should be downloaded.')
                if cancelled and cancelled():
                    raise RuntimeError('Stock download canceled.')
                shutil.copyfile(source_asset, destination)
                return {key: value for key, value in self.candidate.items() if key != 'download_url'}

        workspace = ReviewWorkspace(
            self.draft / 'edit-plan.json', self.root / 'local-review', self.root / 'review-cache',
            provider_factory=MockProvider, render_initial=False)

        def finish(job_id):
            for _ in range(300):
                job = workspace.get_job(job_id)
                if not job['running']:
                    return job
                time.sleep(0.1)
            self.fail('Local review job did not finish in time.')

        search_id = workspace.start_search({
            'enabled': True, 'query': 'person working at a laptop', 'at_frame': 30,
            'duration_frames': 15,
        })
        search = finish(search_id)
        self.assertEqual(search['status'], 'completed')
        self.assertNotIn('download_url', search['candidates'][0])
        apply_id = workspace.start_apply({
            'job_id': search_id, 'candidate_id': 808, 'at_frame': 30, 'duration_frames': 15,
        })
        applied = finish(apply_id)
        self.assertEqual(applied['status'], 'completed', applied['error'])
        self.assertIn('Mock Creator', (workspace.output / 'sources.html').read_text())
        self.assertIn('https://www.pexels.com/video/808/', (workspace.output / 'sources.html').read_text())
        revision = workspace.latest_preview
        streams = probe(revision)['streams']
        self.assertEqual(next(stream['codec_type'] for stream in streams
                              if stream['codec_type'] == 'audio'), 'audio')
        def frame(path, seconds):
            return subprocess.check_output([
                'ffmpeg', '-v', 'error', '-nostdin', '-ss', str(seconds), '-i', str(path),
                '-frames:v', '1', '-vf', 'format=rgb24', '-f', 'rawvideo', '-',
            ])

        self.assertNotEqual(frame(revision, 1.1), frame(self.draft / 'preview.mp4', 1.1))
        self.assertAlmostEqual(tone_level(revision, 0.3, 0.1, 550),
                               tone_level(self.draft / 'preview.mp4', 0.3, 0.1, 550), places=4)
        current_plan = json.loads((workspace.output / 'edit-plan.json').read_text())
        stock_entry = next(item for item in current_plan['timeline'] if item['track'] == 'V3')
        self.assertEqual((stock_entry['at'], stock_entry['source_out']), (30, 15))
        if filmcraft.locate():
            self.assertIsNotNone(workspace.latest_project)
            sequence = json.loads(subprocess.check_output([
                filmcraft.locate(), '--project', workspace.latest_project, 'inspect', 'sequence',
            ]))
            self.assertIn((30, 15), [(item['startFrame'], item['durationFrames'])
                                     for item in sequence['video'][2]['items']])

        remove_id = workspace.start_remove({'placement_id': stock_entry['placement_id']})
        removed = finish(remove_id)
        self.assertEqual(removed['status'], 'completed', removed['error'])
        final_plan = json.loads((workspace.output / 'edit-plan.json').read_text())
        self.assertFalse(any(item['track'] == 'V3' for item in final_plan['timeline']))
        self.assertEqual(len(final_plan['sources']), len(self.plan['sources']))
        self.assertTrue(self.first.is_file())
        self.assertTrue(self.second.is_file())

    def test_dashboard_revision_and_restore(self):
        workspace = ReviewWorkspace(self.draft / 'edit-plan.json', self.root / 'desk', self.root / 'desk-cache')

        def finish(job_id):
            deadline = time.monotonic()+35
            while time.monotonic() < deadline:
                job = workspace.get_job(job_id)
                if not job['running']:
                    self.assertEqual(job['status'], 'completed', job['error'])
                    return
                time.sleep(.05)
            self.fail('Dashboard render timed out')

        finish(workspace.start_initial_render())
        first = workspace.latest_preview
        source = next(s for s in workspace.plan['sources'] if s['audio'])
        operation = dict(action='insert', clip=1, source_id=source['id'], at=60, value=0)
        finish(workspace.start_dashboard('edit', dict(revision=1, operation=operation)))
        self.assertEqual(workspace.state()['timeline'][-1]['track'], 'V3')
        if filmcraft.locate():
            self.assertIsNotNone(workspace.latest_project)
        with self.assertRaisesRegex(ValueError, 'timeline changed'):
            workspace.start_dashboard('edit', dict(revision=1, operation=operation))
        finish(workspace.start_dashboard('restore', dict(revision=2, number=1)))
        self.assertEqual(workspace.plan['timeline'], self.plan['timeline'])
        self.assertTrue(first.is_file())
        self.assertEqual(workspace.revision, 3)

    def test_review_http_api_is_loopback_and_token_protected(self):
        workspace = ReviewWorkspace(
            self.draft / 'edit-plan.json', self.root / 'review-http', self.root / 'review-http-cache',
            render_initial=False)
        server = ThreadingHTTPServer(('127.0.0.1', 0), handler_for(workspace))
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)
        url = f'http://127.0.0.1:{server.server_address[1]}/api/state'
        with self.assertRaises(HTTPError) as error:
            urlopen(url, timeout=5)
        self.assertEqual(error.exception.code, 403)
        error.exception.close()
        request = Request(url, headers={'X-Vlog-Token': workspace.token})
        with urlopen(request, timeout=5) as response:
            state = json.loads(response.read())
        self.assertEqual(state['review_status'], 'Technical checks passed')
        self.assertEqual(state['targeted_passes_remaining'], 2)

    def test_scoped_correction_lifecycle(self):
        self.vlog('correction', 'add', '--plan', self.draft / 'edit-plan.json', '--cut', 1,
                  '--project', 'one', '--decision', 'approved', '--reason', 'Keep the action')
        self.vlog('correction', 'edit', 1, '--reason', 'Keep the whole action')
        self.assertIn('Keep the whole action', self.vlog('correction', 'list'))
        for project, expected in [('one', [1]), ('two', [])]:
            destination = self.root / project
            self.vlog('edit', '--media', self.raw, '--project', project, '--out', destination,
                      '--dry-run', '--no-transcription', '--offline-heuristic')
            plan = json.loads((destination / 'edit-plan.json').read_text())
            self.assertEqual(plan['correction_ids'], expected)
        self.vlog('correction', 'delete', 1)
        self.assertEqual(json.loads(self.vlog('correction', 'list')), [])


if __name__ == '__main__':
    unittest.main()
