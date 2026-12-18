import json
import unittest
from unittest.mock import Mock, patch

from test_model_planning import CAPABILITIES, FakeClient
from video_editor.intelligence import outline
from video_editor.model_planning import ModelPlanningError, _candidate_catalog, _sample_times, plan_locally
from video_editor.plan import candidates, choose, validate


def clip():
    return {'id': 'desk', 'role': 'raw', 'path': '/private/desk.mp4', 'duration': 6,
            'video': {'index': 0}, 'audio': None, 'sha256': 'b' * 64,
            'analysis': {'words': [], 'silences': [], 'shots': [
                {'start': 0, 'end': 3, 'motion': 1},
                {'start': 3, 'end': 6, 'motion': 2}]}}


class IntelligenceTests(unittest.TestCase):
    def test_speech_survives_camera_change(self):
        source = clip()
        for start, end in [(2.8, 3.2), (2.7, 2.99)]:
            source['analysis']['words'] = [
                {'start': start, 'end': end, 'text': 'Hello'},
                {'start': 3.25, 'end': 3.8, 'text': 'world.'}]
            selections = candidates([source], '')
            self.assertEqual([s['transcript'] for s in selections], ['Hello world.'])
            self.assertEqual(selections[0]['out'], 180)
            self.assertEqual(source['analysis']['shots'][0]['end'], 3)

    def test_short_edit_reuses_word_safe_excerpt(self):
        source = clip()
        source['analysis']['shots'] = [{'start': 0, 'end': 6, 'motion': 1}]
        source['analysis']['words'] = [{'start': 0, 'end': 1.21, 'text': 'Hello.'}]
        with self.assertRaisesRegex(ValueError, 'safe cut'):
            choose([source], None, '', 1, [], [])
        _, start, end, _ = choose([source], None, '', 2, [], [])[0]
        self.assertEqual(end, 37)
        catalog, _ = _candidate_catalog([source], {
            'sources': [source], 'duration_frames': end,
            'timeline': [{'track': 'V1', 'source_id': 'desk', 'source_in': start, 'source_out': end}]})
        self.assertEqual(catalog[0]['duration_frames'], 37)

    def test_scene_sampling_bounded(self):
        source = clip()
        source['analysis']['shots'] = [{'start': i/2, 'end': (i+1)/2} for i in range(12)]
        samples = _sample_times(source)
        self.assertEqual(len(samples), 6)
        self.assertEqual((samples[0], samples[-1]), (0.25, 5.75))

    def test_reject_unverified_or_duplicate_outline(self):
        client = Mock()
        scene = {'candidate_id': 'C01', 'duration_frames': 30, 'evidence': [], 'transcript': ''}
        valid = {'candidate_id': 'C01', 'role': 'context'}
        for beats in [[dict(valid, role='invent')], [dict(valid, candidate_id='C03')],
                      [valid, valid], []]:
            client.chat.return_value = {'beats': beats}
            with self.assertRaises(ModelPlanningError):
                outline(client, 'model', [scene, dict(scene, candidate_id='C02')],
                        [], 'brief', 60, ModelPlanningError)

    def test_story_and_visual_evidence_reach_final_planner(self):
        class Client(FakeClient):
            def chat(self, model, messages, schema):
                if 'beats' in schema['properties']:
                    return {'beats': [{'candidate_id': 'C01', 'role': 'action'}]}
                return super().chat(model, messages, schema)

        source = clip()
        base = {'sources': [source], 'brief': 'Show laptop', 'timeline': [],
                'duration_frames': 180, 'theme': None, 'stock_credits': [], 'captions': [],
                'schema_version': 1, 'time_base': '1/30', 'width': 180, 'height': 320}
        client = Client()
        with patch('video_editor.model_planning._extract_frame', return_value=b'frame'):
            plan = plan_locally([source], base, base['brief'], client=client, capabilities=CAPABILITIES)
        validate(plan, [source])
        data = json.loads(client.calls[-1][1][-1]['content'])
        first, second = data['candidate_segments']
        self.assertEqual(first['evidence'], ['S01F01'])
        self.assertEqual(second['evidence'], ['S01F02'])
        self.assertGreater(first['relevance_score'], first['visual_motion_score'])
        self.assertEqual(data['proposed_story'][0]['role'], 'action')
        self.assertEqual(plan['editorial_analysis']['selected'][0]['evidence'], ['S01F01'])

class PhaseTwoTests(unittest.TestCase):
    def test_latest_feedback_only_for_matching_content(self):
        source = clip()
        base = {'sources': [source], 'duration_frames': 180}
        cut = dict(sha256=source['sha256'], track='V1', source_in=0, source_out=90)
        notes = [dict(decision='approved', cut=dict(cut, sha256='other')),
                 dict(decision='rejected', cut=cut), dict(decision='approved', cut=cut)]
        catalog, _ = _candidate_catalog([source], base, corrections=notes)
        self.assertEqual([c['previous_decision'] for c in catalog], ['rejected', None])

    def test_local_cutaways_are_grounded_and_reviewed(self):
        from video_editor.cutaways import add_cutaways, proposals
        source = clip()
        host = dict(clip(), id='host', sha256='a' * 64, audio={'index': 1})
        host['analysis']['words'] = [dict(text='laptop', start=1.2, end=1.55)]
        obs = dict(source_id='desk', source_role='raw', frame_id='F1', timestamp=1.5,
                   visible_action='Typing on a laptop', subjects=['laptop'], visual_details='',
                   confidence=.92, obvious_problems=[], uncertainty='')
        plan = dict(sources=[host, source], model_observations=[obs], duration_frames=180,
                    timeline=[dict(track='V1', source_id='host', source_in=0, source_out=180, at=0)])
        client = Mock()
        client.chat.return_value = {'keep': [8]}
        with self.assertRaises(ModelPlanningError):
            add_cutaways(plan, client)
        client.chat.return_value = {'keep': []}
        add_cutaways(plan, client)
        self.assertEqual(len(plan['timeline']), 1)
        client.chat.return_value = {'keep': [0]}
        add_cutaways(plan, client)
        self.assertEqual(plan['timeline'][1]['at'], 36)
        self.assertEqual(plan['timeline'][1]['operation'], 'local_broll')
        for change in [dict(confidence=.3), dict(source_role='reference'), dict(obvious_problems=['blur'])]:
            plan['model_observations'] = [dict(obs, **change)]
            self.assertFalse(proposals(plan))

    def test_preview_review_uses_bounded_rendered_frames(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from video_editor.model_planning import review_preview
        with TemporaryDirectory() as folder:
            frames = Path(folder) / 'review-frames'
            frames.mkdir()
            for n in range(11):
                (frames / f'{n * 30:06}.jpg').write_bytes(b'local-frame')
            results = review_preview(Path(folder), FakeClient())
            self.assertEqual(len(results), 8)
            self.assertEqual((results[0]['timestamp'], results[-1]['timestamp']), (0, 10))
            self.assertTrue(all(o['source_role'] == 'preview' for o in results))
