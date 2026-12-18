import io
import json
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit

from video_editor.model_planning import (
    OLLAMA_ROOT, OBSERVATION_SCHEMA, PLANNING_MODEL, VISION_MODEL,
    ModelPlanningError, OllamaClient, _sample_times, plan_locally,
)
from video_editor.plan import validate


CAPABILITIES = [
    {'id': 'ffmpeg', 'kind': 'renderer', 'version': 'system',
     'supported_operations': ['local cuts', 'captions', 'audio'], 'prerequisites': []},
    {'id': 'plan-editorial-cut', 'kind': 'skill', 'version': 'workspace',
     'supported_operations': ['story', 'cuts'], 'prerequisites': []},
    {'id': 'design-video-graphics', 'kind': 'skill', 'version': 'workspace',
     'supported_operations': ['captions', 'overlays'], 'prerequisites': []},
    {'id': 'design-video-sound', 'kind': 'skill', 'version': 'workspace',
     'supported_operations': ['dialogue', 'sound cues'], 'prerequisites': []},
    {'id': 'verify-media-delivery', 'kind': 'skill', 'version': 'workspace',
     'supported_operations': ['review'], 'prerequisites': []},
]


class FakeClient:
    def __init__(self, *, missing=(), selected_audio=False):
        self.calls = []
        self.missing = set(missing)
        self.selected_audio = selected_audio

    def models(self):
        return {VISION_MODEL, PLANNING_MODEL} - self.missing

    def chat(self, model, messages, schema):
        self.calls.append((model, messages, schema))
        if model == VISION_MODEL:
            prompt = messages[0]['content']
            labels = json.loads(prompt.split('Frame labels: ', 1)[1])
            return {'observations': [{
                'frame_id': label['frame_id'], 'visible_action': 'A person types at a desk.',
                'subjects': ['person', 'laptop'], 'framing': 'Medium shot.',
                'scene_change': 'No scene change observed.', 'motion': 'Hands move over the keyboard.',
                'visual_details': 'Desk and laptop are visible.', 'obvious_problems': [],
                'confidence': 0.9, 'uncertainty': '',
            } for label in labels]}
        return {
            'segments': [{'candidate_id': 'C01', 'purpose': 'Keep the complete action.'}],
            'stock_suggestions': [{
                'query': 'hands typing on laptop', 'at_frame': 15, 'duration_frames': 15,
                'reason': 'A close-up would clarify the interaction.',
            }],
            'sound_cue_suggestions': [],
            'caption_choice': 'none',
            'sound_choice': 'preserve_source_audio' if self.selected_audio else 'source_audio_absent',
            'renderer_id': 'ffmpeg',
            'skill_selections': [],
            'unsupported_requests': [],
            'notes': 'One continuous action is sufficient.',
        }


class ModelPlanningTests(unittest.TestCase):
    def test_local_vision_and_planner_output_is_strictly_grounded(self):
        source = {
            'id': 'source-hash-1234', 'path': '/private/clip-name.mp4', 'role': 'raw',
            'sha256': 'a' * 64, 'duration': 3.0, 'video': {'index': 0}, 'audio': None,
            'analysis': {'shots': [{'start': 0.0, 'end': 3.0, 'motion': 0}], 'words': [], 'silences': []},
        }
        base_plan = {
            'brief': 'Show the full desk action.', 'sources': [source],
            'timeline': [{'source_id': source['id'], 'source_in': 0, 'source_out': 90,
                          'at': 0, 'track': 'V1', 'operation': 'cut', 'purpose': 'Full clip'}],
            'duration_frames': 90, 'theme': None, 'stock_credits': [], 'captions': [],
            'schema_version': 1, 'time_base': '1/30', 'width': 180, 'height': 320,
        }
        client = FakeClient()
        with patch('video_editor.model_planning._extract_frame', return_value=b'local-frame'):
            plan = plan_locally([source], base_plan, base_plan['brief'], client=client,
                                capabilities=CAPABILITIES)
        self.assertEqual(plan['planner'], f'{VISION_MODEL} + {PLANNING_MODEL}')
        self.assertEqual(len(plan['model_observations']), 2)
        self.assertEqual(plan['timeline'][0]['purpose'], 'Keep the complete action.')
        self.assertEqual(plan['stock_suggestions'][0]['query'], 'hands typing on laptop')
        self.assertEqual([call[0] for call in client.calls], [VISION_MODEL, PLANNING_MODEL])
        self.assertEqual(client.calls[-1][2]['properties']['segments']['maxItems'], 1)
        validate(plan, [source])
        payload = json.dumps(client.calls[-1][1])
        self.assertNotIn(source['path'], payload)

    def test_quiet_sound_suggestions_are_kept_out_of_verified_speech(self):
        source = {
            'id': 'source-hash-1234', 'path': '/private/clip-name.mp4', 'role': 'raw',
            'sha256': 'a' * 64, 'duration': 3.0, 'video': {'index': 0}, 'audio': {'index': 1},
            'analysis': {
                'shots': [{'start': 0.0, 'end': 3.0, 'motion': 0}],
                'words': [{'text': 'hello', 'start': 0.1, 'end': 0.4}], 'silences': [],
            },
        }
        base_plan = {
            'brief': 'Keep the full action.', 'sources': [source],
            'timeline': [{'source_id': source['id'], 'source_in': 0, 'source_out': 90,
                          'at': 0, 'track': 'V1', 'operation': 'cut', 'purpose': 'Full clip'}],
            'duration_frames': 90, 'theme': None, 'stock_credits': [], 'captions': [],
            'schema_version': 1, 'time_base': '1/30', 'width': 180, 'height': 320,
        }
        cue = {
            'kind': 'chirp', 'at_frame': 60, 'duration_frames': 4,
            'gain_db': -18, 'reason': 'A quiet confirmation tone marks the visible result.',
        }

        class CueClient(FakeClient):
            def chat(self, model, messages, schema):
                response = super().chat(model, messages, schema)
                if model == PLANNING_MODEL:
                    response['sound_cue_suggestions'] = [cue]
                return response

        with patch('video_editor.model_planning._extract_frame', return_value=b'local-frame'):
            plan = plan_locally([source], base_plan, base_plan['brief'],
                                client=CueClient(selected_audio=True), capabilities=CAPABILITIES)
        self.assertEqual(plan['sound_cue_suggestions'][0]['at_frame'], 60)
        validate(plan, [source])

        cue['at_frame'] = 6
        with patch('video_editor.model_planning._extract_frame', return_value=b'local-frame'):
            with self.assertRaisesRegex(ModelPlanningError, 'over a verified speech segment'):
                plan_locally([source], base_plan, base_plan['brief'],
                             client=CueClient(selected_audio=True), capabilities=CAPABILITIES)

    def test_local_reference_is_inspected_and_transcript_captions_are_added(self):
        source = {
            'id': 'source-hash-1234', 'path': '/private/clip-name.mp4', 'role': 'raw',
            'sha256': 'a' * 64, 'duration': 3.0, 'video': {'index': 0}, 'audio': {'index': 1},
            'analysis': {
                'shots': [{'start': 0.0, 'end': 3.0, 'motion': 0}],
                'words': [{'text': 'hello', 'start': 0.1, 'end': 0.4},
                          {'text': 'world.', 'start': 0.45, 'end': 0.7}],
                'silences': [],
            },
        }
        reference = {
            'id': 'reference-hash-5678', 'path': '/private/reference.jpg', 'role': 'reference',
            'duration': 0.0, 'video': None, 'audio': None,
            'analysis': {'shots': [], 'words': [], 'silences': []},
        }
        base_plan = {
            'brief': 'Caption the spoken line and use the visual reference for pacing.',
            'sources': [source], 'references': [reference],
            'timeline': [{'source_id': source['id'], 'source_in': 0, 'source_out': 90,
                          'at': 0, 'track': 'V1', 'operation': 'cut', 'purpose': 'Full clip'}],
            'duration_frames': 90, 'theme': None, 'stock_credits': [], 'captions': [],
            'schema_version': 1, 'time_base': '1/30', 'width': 180, 'height': 320,
        }

        class CaptionClient(FakeClient):
            def chat(self, model, messages, schema):
                result = super().chat(model, messages, schema)
                if model == PLANNING_MODEL:
                    result['caption_choice'] = 'transcript'
                    result['skill_selections'] = [{
                        'skill_id': 'design-video-graphics',
                        'reason': 'Readable captions support the spoken line.',
                    }]
                return result

        client = CaptionClient(selected_audio=True)
        with patch('video_editor.model_planning._extract_frame', return_value=b'local-frame'):
            plan = plan_locally([source], base_plan, base_plan['brief'], client=client,
                                capabilities=CAPABILITIES)
        self.assertTrue(plan['captions'])
        self.assertEqual(plan['captions'][0]['text'], 'hello world.')
        self.assertTrue(any(item['source_role'] == 'reference' for item in plan['model_observations']))
        self.assertEqual(plan['preflight']['skill_selections'][0]['skill_id'], 'design-video-graphics')
        planner_payload = json.dumps(client.calls[-1][1])
        self.assertIn('reference-hash-5678', planner_payload)
        self.assertNotIn(reference['path'], planner_payload)

    def test_missing_local_model_fails_without_heuristic_fallback(self):
        source = {
            'id': 'source-hash-1234', 'path': '/private/clip.mp4', 'role': 'raw',
            'sha256': 'a' * 64, 'duration': 3.0, 'video': {'index': 0}, 'audio': None,
            'analysis': {'shots': [{'start': 0.0, 'end': 3.0, 'motion': 0}], 'words': [], 'silences': []},
        }
        plan = {'brief': '', 'sources': [source], 'timeline': [], 'duration_frames': 90,
                'theme': None, 'stock_credits': [], 'captions': [],
                'schema_version': 1, 'time_base': '1/30', 'width': 180, 'height': 320}
        client = FakeClient(missing={PLANNING_MODEL})
        with self.assertRaisesRegex(ModelPlanningError, PLANNING_MODEL):
            plan_locally([source], plan, '', client=client, capabilities=CAPABILITIES)
        self.assertFalse(client.calls)

    def test_ollama_requests_are_local_and_use_structured_output(self):
        response_body = json.dumps({'message': {'content': '{"observations":[]}'}}).encode()
        seen = []

        def opener(request, timeout):
            seen.append((request, timeout))
            return io.BytesIO(response_body)

        client = OllamaClient(opener=opener, timeout=60)
        self.assertEqual(client.chat(VISION_MODEL, [{'role': 'user', 'content': 'local'}],
                                     OBSERVATION_SCHEMA), {'observations': []})
        request, timeout = seen[0]
        self.assertEqual(urlsplit(request.full_url).netloc, urlsplit(OLLAMA_ROOT).netloc)
        self.assertEqual(timeout, 60)
        payload = json.loads(request.data)
        self.assertEqual(payload['format'], OBSERVATION_SCHEMA)
        self.assertEqual(payload['stream'], False)
        self.assertEqual(payload['options']['num_predict'], 3072)
        self.assertEqual(payload['options']['num_ctx'], 4096)
        self.assertFalse(payload['think'])
        self.assertEqual(payload['keep_alive'], 0)

    def test_visual_samples_are_timestamped_and_bounded(self):
        source = {
            'duration': 64.0, 'role': 'raw', 'analysis': {'shots': [{'start': 0.0, 'end': 64.0}]},
        }
        self.assertEqual(_sample_times(source), [16.0, 48.0])

    def test_unlisted_candidate_is_rejected_without_fallback(self):
        class InvalidClient(FakeClient):
            def chat(self, model, messages, schema):
                if model == VISION_MODEL:
                    return super().chat(model, messages, schema)
                return {'segments': [{'candidate_id': 'private/path.mp4',
                                      'purpose': 'Invented source'}],
                        'stock_suggestions': [], 'sound_cue_suggestions': [],
                        'caption_choice': 'none', 'sound_choice': 'source_audio_absent',
                        'renderer_id': 'ffmpeg', 'skill_selections': [],
                        'unsupported_requests': [], 'notes': ''}

        source = {
            'id': 'source-hash-1234', 'path': '/private/clip.mp4', 'role': 'raw',
            'sha256': 'a' * 64, 'duration': 3.0, 'video': {'index': 0}, 'audio': None,
            'analysis': {'shots': [{'start': 0.0, 'end': 3.0, 'motion': 0}], 'words': [], 'silences': []},
        }
        plan = {'brief': '', 'sources': [source], 'timeline': [], 'duration_frames': 90,
                'theme': None, 'stock_credits': [], 'captions': [],
                'schema_version': 1, 'time_base': '1/30', 'width': 180, 'height': 320}
        with patch('video_editor.model_planning._extract_frame', return_value=b'local-frame'):
            with self.assertRaisesRegex(ModelPlanningError, 'outside the validated candidate list'):
                plan_locally([source], plan, '', client=InvalidClient(), capabilities=CAPABILITIES)


if __name__ == '__main__':
    unittest.main()
