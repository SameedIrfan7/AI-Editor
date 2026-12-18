import io
import json
import subprocess
import unittest
import wave
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from datetime import datetime
import numpy as np
from video_editor import coverage,creator_profile as profile,creator_agents as agents,reading,story,voice
from video_editor.director_plan import plan,spans
from video_editor.director_audio import mix,SPF
from video_editor.media import inspect
from video_editor.director import validate_project


class CreatorTests(unittest.TestCase):
    def setUp(self):
        folder=TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.dir=Path(folder.name)

    def test_library_from_reference(self):
        from video_editor.tool_library import tools,integrations
        entries=tools()
        self.assertEqual(len({x['name'] for x in entries}),113)
        self.assertEqual(sum(x['shortlist'] for x in entries),20)
        self.assertTrue(all(not x['url'] or x['url'].startswith('https://') for x in entries))
        self.assertLessEqual(set(integrations()),{x['name'] for x in entries})

    def test_screen_text_hierarchy(self):
        rows=[dict(text=['fi budget.xlsx'],visible='budget.xlsx file'),dict(text=['fy budget_v2.xlsx'],visible='budget_v2.xlsx file'),
              dict(text=['Set permissions','Ask for help'],visible='Set permissions'),dict(text=['Can you','read this?'],visible='Can you read this?'),
              dict(text=['| Save the completed file.'],visible='Save the completed')]
        scenes=[dict(shot=0,line='Brand',look='focus',start=0),dict(shot=4,line='Save the completed',look='drift',start=90)]
        story.hierarchy(scenes,rows,[])
        self.assertEqual(scenes[0]['documents'],['budget.xlsx','budget_v2.xlsx'])
        self.assertEqual(scenes[1]['line'],'Save the completed file.')
        checked,_=story.verify_choices(rows,[[2,3]],[dict(shot='2',title='Something unrelated')])
        self.assertEqual(checked[0]['title'],'Can you read this?')

    def test_index_complete_hard_cut_and_end(self):
        video=self.dir/'test.mp4'
        subprocess.run(['ffmpeg','-nostdin','-v','error','-f','lavfi','-i','color=c=black:s=128x72:r=30:d=3',
                        '-f','lavfi','-i','color=c=white:s=128x72:r=30:d=2','-filter_complex','[0:v][1:v]concat=n=2:v=1:a=0',
                        '-c:v','libx264','-threads','1',str(video)],check=True)
        src=inspect(video,'raw')
        rows=coverage.segments(src)
        from video_editor.picture_check import measure
        try:
            import scenedetect,cv2
        except ImportError:pass
        else:
            report=measure(video,150)
            self.assertIn(90,report['visual_changes'])
            self.assertEqual(report['near_static_ranges'],[[0,90],[90,150]])
        self.assertEqual(rows[0][0],0)
        self.assertEqual(rows[-1][1],150)
        self.assertIn(90,[r[0] for r in rows])
        self.assertEqual(sum(b-a for a,b,i in rows),150)
        self.assertTrue(all(a<=i<b and b-a<=63 for a,b,i in rows))

    def test_read_multiline_and_retry_empty_panel(self):
        from PIL import Image
        class Vision:
            calls=0
            def describe_panels(self,*a,**kw):
                self.calls+=1
                return {'P0':'First\n label','P1':''} if self.calls==1 else {'P0':'Second label'}
        client=Vision()
        sources={'V1':dict(video=True,sha256='f'*64)}
        with patch.object(coverage,'segments',return_value=[(0,45,22),(45,90,66)]),patch.object(coverage,'sample',return_value=Image.new('RGB',(90,160))):
            rows=coverage.index(client,sources,self.dir)
            self.assertEqual([r['visible'] for r in rows],['First label','Second label'])
            self.assertEqual(coverage.index(client,sources,self.dir),rows)
            self.assertEqual(client.calls,2)

    def test_untrusted_logo(self):
        p=self.dir/'alpha-logo.svg'
        (self.dir/'other-logo.png').touch()
        p.write_text('<svg viewBox="0 0 30 10"><script>unsafe</script></svg>')
        self.assertEqual(reading.find_logo(dict(path=str(self.dir/'alpha_launch_trailer.mp4'))),p)
        with self.assertRaises(ValueError):reading.logo(p,self.dir/'image.png')
        p.write_text('<svg viewBox="0 0 30 10"><path fill="url(https://example.com/a)"/></svg>')
        with self.assertRaises(ValueError):reading.logo(p,self.dir/'image.png')

    def test_title_correction_and_ending(self):
        rows=[dict(text=['Green apples'],visible='Green apples',frame=13,end=60),
              dict(text=['Visit the farm','fruit.example.com'],visible='Garden',frame=78,end=120),
              dict(text=['Visit the farm','fruit.example.com'],visible='Sign',frame=140,end=180)]
        self.assertIsNone(story.destination(rows[:2]))
        for r in rows[1:]:r['text'][-1]='fruit.test'
        self.assertIsNone(story.destination(rows))
        for r in rows[1:]:r['text'][-1]='orchard.com'
        self.assertEqual(story.destination(rows),'orchard.com')
        decisions=[dict(title='insert logo',style='focus',shot='0'),dict(title='Green shoe',style='focus',shot='2')]
        result,issues=story.polish_plan(rows,[(0,90),(90,180)],decisions,'Orchard','orchard.com',True,'#f17589')
        self.assertEqual(result[0]['line'],'Green apples')
        self.assertEqual(result[1]['line'],'Visit the farm')
        self.assertEqual(result[1]['look'],'signature')
        self.assertGreaterEqual(len(issues),2)
        self.assertEqual(story.candidates(rows,[(0,90),(90,180)],180),[[0,1],[2]])
        validate_project(dict(width=1080,height=1920,frames=180,story=True,fps=30,scenes=result,captions=[],clips=[]))

    def test_duplicate_gets_one_model_revision(self):
        class Client:
            calls=0
            def chat(self,*args,**kwargs):
                self.calls+=1
                return dict(palette='ice',S0=dict(line='Title card' if self.calls==1 else 'Open the book',
                           look='wave',sound='sweep',media='none'))
        client=Client()
        _,scenes=plan(client,'books',[(0,60)],[],{},[],self.dir,False)
        self.assertEqual(client.calls,2)
        self.assertEqual(scenes[0]['line'],'Open the book')

    def test_source_time_in_second_clip(self):
        class Client:
            def chat(self,model,messages,*args,**kwargs):
                data=json.loads(messages[-1]['content'])
                assert data['footage']==[dict(source='V2',time=3.5,visible='a pear',text=[])]
                return dict(palette='ice',S0=dict(line='Pear',look='wave',sound='rise',media='none'))
        obs=[dict(id='V1',frame=15,visible='a plum'),dict(id='V2',frame=15,timelineFrame=105,visible='a pear')]
        plan(Client(),'fruit',[(90,120)],[],{},obs,self.dir,True)

    def test_music_transcription_needs_confirmation(self):
        from types import SimpleNamespace as T
        from video_editor.media import questionable,corroborated
        weak=T(start=2,end=5,text='Hello everyone',words=[T(probability=.25)],avg_logprob=-.95,no_speech_prob=.82)
        clear=T(start=2,end=5,text='Hello everyone',words=[T(probability=.96)],avg_logprob=-.13,no_speech_prob=.001)
        self.assertTrue(questionable(weak))
        self.assertFalse(questionable(clear))
        self.assertFalse(corroborated(weak,[]))
        self.assertTrue(corroborated(weak,[clear]))
        clear.start=21
        self.assertFalse(corroborated(weak,[clear]))

    def test_capture_and_gain(self):
        proc=subprocess.Popen(['ffmpeg','-nostdin','-v','error','-f','lavfi','-i','sine=duration=0.5:sample_rate=48000',
                               '-ac','1','-f','s16le','pipe:1'],stdout=subprocess.PIPE)
        levels=[]
        src=voice.capture(proc,self.dir/'dry.wav',lambda peak,sec:levels.append((peak,sec)))
        proc.stdout.close()
        self.assertAlmostEqual(levels[-1][1],.5,places=3)
        self.assertGreater(max(x for x,_ in levels),-22)
        with self.assertRaises(ValueError):voice.enroll(src,False)
        with self.assertRaises(ValueError):voice.config(gain=100)
        voice.polish(src,self.dir/'processed.wav',voice.config(gain=18,bass=5,treble=3,spatial=81,noise=True))
        with wave.open(str(self.dir/'processed.wav')) as f:
            self.assertEqual(f.getnchannels(),2)
            data=np.frombuffer(f.readframes(f.getnframes()),'<i2').reshape(-1,2)
            self.assertGreater(np.max(np.abs(data)),100)
            self.assertLess(np.max(np.abs(data)),29500)
            self.assertFalse(np.array_equal(data[:,0],data[:,1]))

    def test_score_and_cuts(self):
        (self.dir/'public').mkdir()
        total=300
        ranges=spans(total,[])
        scenes=[dict(start=a,end=b,sound='sweep') for a,b in ranges]
        mix(self.dir,dict(brief='A cinematic story',frames=total,scenes=scenes),np.zeros((total*SPF,2),'float32'),None,False)
        manifest=json.loads((self.dir/'audio-manifest.json').read_text())
        self.assertTrue(all(e['frame']%15==0 for e in manifest['events']))
        self.assertTrue(manifest['peak_dbfs']<-.5)
        with wave.open(str(self.dir/'public/mix.wav')) as wav:
            self.assertEqual(wav.getnframes(),total*SPF)
            self.assertEqual(wav.getnchannels(),2)

    def test_public_data(self):
        self.assertEqual(len(set(r[0] for r in agents.ROLES)),10)
        self.assertFalse(agents.safe_url('https://github.com.example.net/project'))
        self.assertFalse(agents.safe_url('file:///etc/passwd'))
        self.assertFalse(agents.safe_url('javascript:alert(1)'))
        with self.assertRaises(ValueError):agents.parse('Reddit',b'<!DOCTYPE rss><rss/>')
        data=b'<rss><channel><item><title>Ice cream</title><link>https://news.google.com/a</link></item></channel></rss>'
        pool=agents.parse('Reels coverage',data)
        self.assertEqual(pool[0]['title'],'Ice cream')
        self.assertIsNone(pool[0]['rank'])
        self.assertIn('Instagram Reels',agents.idea(dict(role='Instagram Reels',action='film'),pool[0],profile.DEFAULT))

    def test_research_cache_and_escape(self):
        rows=[dict(agents.item('<script>unsafe</script>','https://music.apple.com/in/',rank=1),source='Apple Music India')]
        def get(pair):return pair[0],rows if pair[0]=='Apple Music India' else [],'' if pair[0]=='Apple Music India' else 'unavailable'
        with patch.object(agents,'DEST',self.dir),patch.object(agents,'retrieve',side_effect=get) as fetch:
            first=agents.daily()
            self.assertEqual(agents.daily(),first)
            self.assertEqual(fetch.call_count,len(agents.SOURCES))
            self.assertEqual(len(first['desks']),10)
            self.assertNotIn('<script>',next(self.dir.glob('*.html')).read_text())
        with patch.object(agents,'DEST',self.dir),patch.object(agents,'retrieve',side_effect=lambda arg:(arg[0],[],'offline')):
            with self.assertRaises(ValueError):agents.daily(refresh=True)
            self.assertEqual(agents.daily(),first)

    def test_approval_memory_opt_in(self):
        with patch.object(profile,'PROFILE',self.dir/'prefs.json'),patch.object(profile,'HOME',self.dir):
            self.assertEqual(profile.preferences(),'')
            profile.save(dict(style='Calm',password='ignore this'))
            for i in range(8):profile.approve(dict(frames=45,scenes=[dict(line=str(i),look='wave')]))
            self.assertEqual(len(profile.load()['approved']),5)
            self.assertNotIn('password',profile.load())
            profile.clear()
            self.assertEqual(profile.load()['approved'],[])
            self.assertEqual(profile.load()['style'],'Calm')
