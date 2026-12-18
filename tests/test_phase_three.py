import unittest
from unittest.mock import Mock

from video_editor.model_planning import PLANNING_MODEL, ModelPlanningError
from video_editor.rhythm import reference_style, sync
from video_editor.search import search


class PhaseThreeTests(unittest.TestCase):
    def test_semantic_search_excludes_reference_and_invalid_model_keys(self):
        client = Mock()
        client.models.return_value = {PLANNING_MODEL}
        client.chat.return_value = {'T0': ['dog'], 'T1': ['dog', 'play'], 'T2': ['writing']}
        source = dict(id='s', duration=8, role='raw', path='/private/raw.mp4')
        obs = dict(source_id='s', source_role='raw', timestamp=1.5, subjects=[], visual_details='',
                   visible_action='A puppy runs.')
        plan = dict(sources=[source], model_observations=[obs, dict(obs, visible_action='Writing.'),
                                                         dict(obs, source_role='reference')])
        results = search(plan, 'canine', client)
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]['seconds'], 1.5)
        self.assertNotIn(source['path'], str(client.chat.call_args))
        client.chat.return_value = {'T0': ['dog'], 'T1': ['dog'], 'unknown': ['cat']}
        with self.assertRaises(ModelPlanningError):
            search(plan, 'canine', client)

    def test_sync_respects_handles_and_audio(self):
        a = dict(id='a', duration=4, audio=None)
        b = dict(a, id='b', audio={'index': 1})
        cut = dict(track='V1', source_id='a', at=0, source_in=0, source_out=60, operation='cut')
        other = dict(cut, source_id='b', at=60)
        plan = dict(theme=None, captions=[], sources=[a,b], timeline=[cut, other])
        self.assertEqual(sync(plan, [63]), [])
        b['audio'] = None
        self.assertEqual(sync(plan, [56]), [])
        self.assertEqual(sync(plan, [63]), [[60, 63]])
        self.assertEqual((cut['source_out'], other['source_in'], other['at']), (63, 3, 63))
        self.assertEqual(other['at'] + other['source_out'] - other['source_in'], 120)

    def test_reference_measurement(self):
        ref = dict(video={'index': 0}, analysis=dict(shots=[
            dict(start=0, end=1, motion=2), dict(start=1, end=4, motion=6)]))
        self.assertEqual(reference_style([ref]), dict(shots=2, median_seconds=2,
                                                       short_fraction=.5, median_motion=4))
        self.assertIsNone(reference_style([]))
