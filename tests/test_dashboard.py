import unittest
from unittest.mock import Mock

from video_editor.dashboard import propose, revise
from video_editor.model_planning import PLANNING_MODEL


class DashboardTests(unittest.TestCase):
    def setUp(self):
        source = dict(id='source', path='/private/test.mp4', role='raw', sha256='a'*64,
                      duration=6, video={'index': 0}, audio=None, analysis={'words': []})
        first = dict(at=0, source_in=0, source_out=90, track='V1', operation='cut',
                     purpose='Opening', source_id='source')
        second = dict(first, at=90, source_in=90, source_out=180, purpose='Result')
        self.plan = dict(sources=[source], timeline=[first, second], duration_frames=180, theme=None,
                         schema_version=1, time_base='1/30', width=320, height=180,
                         captions=[dict(start=100, end=150, text='Result')])

    def test_ripple_and_cue_follow_clip(self):
        self.plan['audio_asset'] = dict(kind='cue', frame=120, gain_db=-18)
        edited, _ = revise(self.plan, dict(action='trim_end', clip=1, value=15))
        self.assertEqual(edited['duration_frames'], 165)
        self.assertEqual(edited['captions'][0]['start'], 85)
        self.assertEqual(edited['audio_asset']['frame'], 105)
        self.assertEqual(self.plan['timeline'][0]['source_out'], 90)
        swapped, _ = revise(edited, dict(action='earlier', clip=2))
        self.assertEqual(swapped['captions'][0]['start'], 10)
        self.assertEqual(swapped['audio_asset']['frame'], 30)
        with self.assertRaisesRegex(ValueError, 'cue anchor'):
            revise(swapped, dict(action='delete', clip=1))

    def test_cutaway_is_separate_and_removable(self):
        edited, _ = revise(self.plan, dict(action='insert', clip=1, source_id='source', at=45, value=90))
        self.assertEqual(edited['timeline'][-1]['operation'], 'local_broll')
        restored, _ = revise(edited, dict(action='remove_cutaway', clip=3))
        self.assertEqual(restored, self.plan)

    def test_split_and_invalid_cuts(self):
        split, _ = revise(self.plan, dict(action='split', clip=1, value=40))
        self.assertEqual([e['at'] for e in split['timeline']], [0, 40, 90])
        self.plan['sources'][0]['analysis']['words'] = [dict(start=.3, end=.6, text='here')]
        for value in (0, 15, 90, True):
            with self.assertRaises(ValueError):
                revise(self.plan, dict(action='trim_start', clip=1, value=value))

    def test_chat_returns_only_typed_proposals(self):
        client = Mock()
        client.models.return_value = {PLANNING_MODEL}
        client.chat.return_value = dict(action='trim_end', clip=1, value=15)
        op = propose(self.plan, 'Trim half a second', 1, client)
        self.assertNotIn('/private/', str(client.chat.call_args))
        self.assertEqual(op['value'], 15)
        self.assertEqual(self.plan['duration_frames'], 180)
        client.chat.return_value = dict(op, command='unknown')
        with self.assertRaises(ValueError):
            propose(self.plan, 'Trim half a second', 1, client)
