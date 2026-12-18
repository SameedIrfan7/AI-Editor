import io
import json
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
import unittest
import wave

import numpy as np
from PIL import Image

from video_editor.director import validate_project, accent
from video_editor.director_audio import scripted_words, mix, SPF
from video_editor.director_delivery import sheets
from video_editor.director_mesh import sculpture
from video_editor.director_plan import insert_window, timing, spans, plan, ModelPlanningError
from video_editor.plan import frame_count
from video_editor.model_planning import OllamaClient, VISION_MODEL


class DirectorTests(unittest.TestCase):
    def setUp(self):
        temp=TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder=Path(temp.name)
        (self.folder/'public').mkdir()
        self.p=dict(width=1080,height=1920,frames=31,fps=30,clips=[],
                    scenes=[dict(start=0,end=31,line='Hello',look='mesh',sound='rise',accent='#abcdef')],
                    captions=[])

    def test_caption_pause_and_clamp(self):
        w=[dict(text='One,',start=0,end=.3),dict(text='two',start=.25,end=.5),
           dict(text='three',start=1,end=1.7)]
        cap=timing(w,31)
        self.assertEqual([(c['start'],c['end']) for c in cap],[(0,9),(9,15),(30,31)])
        for c in cap:c['color']='#56eff2'
        self.p['captions']=cap
        validate_project(self.p)
        cap[1]['start']=cap[1]['words'][0]['start']=8
        with self.assertRaises(ValueError):validate_project(self.p)

    def test_name_alignment(self):
        r=[dict(text='film',start=.1,end=.23),dict(text='craft',start=.24,end=.38)]
        self.assertEqual(scripted_words('FilmCraft',r),[dict(text='FilmCraft',start=.1,end=.38)])
        self.assertEqual(scripted_words('Something else',r),r)

    def test_subject_has_priority_over_title(self):
        scene=dict(start=0,end=77,media='A1',line='Tech mystery')
        captions=[dict(words=[dict(text='tech',start=8,end=14),dict(text='phones',start=55,end=62)])]
        start,stop=insert_window(scene,captions,[dict(id='A1',visible='Phone on table')])
        self.assertTrue(start>14 and start+8<55 and stop-6>=62)

    def test_nominal_rate(self):
        for n in range(1,1200):
            self.assertEqual(frame_count(round(n/30,6)),n)
        self.assertEqual(spans(180,[],[94]),[(0,94),(94,180)])

    def test_matching_color(self):
        self.assertEqual(accent(Image.new('RGB',(8,8),'black'),'#675432'),'#675432')
        self.assertTrue(accent(Image.new('RGB',(8,8),'blue'),'#675432').endswith('ff'))

    def test_graphics_and_review_are_data(self):
        mesh=sculpture(self.folder/'scene.glb','#efcdab')
        magic,version,size=struct.unpack('<4sII',(self.folder/'scene.glb').read_bytes()[:12])
        self.assertEqual((magic,version,size),(b'glTF',2,(self.folder/'scene.glb').stat().st_size))
        self.assertEqual(len(mesh['faces']),102)
        self.p['scenes'][0]['line']='=1</script><script>untrusted'
        sheets(self.folder,self.p)
        self.assertNotIn('</script><script>untrusted',(self.folder/'review.html').read_text())
        self.assertIn("'=1",(self.folder/'timing.csv').read_text())
        self.p['scenes'][0]['file']='../raw.mp4'
        with self.assertRaises(ValueError):validate_project(self.p)

    def test_local_vision_request_is_bounded(self):
        requests=[]
        def reply(request,timeout):
            requests.append(request)
            return io.BytesIO(json.dumps(dict(response=json.dumps(dict(P0='A circuit board')))).encode())
        result=OllamaClient(opener=reply).describe_panels('Describe P0','abc',{'type':'object'})
        self.assertEqual(result['P0'],'A circuit board')
        req=requests[0]
        self.assertEqual(req.full_url,'http://127.0.0.1:11434/api/generate')
        sent=json.loads(req.data)
        self.assertEqual(sent['model'],VISION_MODEL)
        self.assertLessEqual(sent['options']['num_predict'],256)
        self.assertEqual(sent['images'],['abc'])

    def test_incomplete_local_vision_stops(self):
        def truncated(request,timeout):
            return io.BytesIO(b'{"done_reason":"length","response":"{}"}')
        with self.assertRaises(ModelPlanningError):
            OllamaClient(opener=truncated).describe_panels('Describe P0','abc',{})

    def test_image_subject_only_for_opt_in_generation(self):
        class Visual:
            def chat(self,model,messages,schema,**kwargs):
                assert 'subject' in schema['properties']['S0']['required']
                return dict(palette='ice',S0=dict(line='Slow down',look='mesh',sound='rise',media='none',
                                                subject='a processor mounted on a circuit board'))
        _,scenes=plan(Visual(),'film',[(0,31)],[],{},[],self.folder,False,generate=True)
        self.assertIn('processor',scenes[0]['subject'])

    def test_unknown_visual_cannot_be_selected(self):
        class Bad:
            def chat(self,*args,**kwargs):
                return dict(palette='ice',S0=dict(line='hello',look='mesh',sound='rise',media='../../x.mp4'))
        with self.assertRaises(ModelPlanningError):
            plan(Bad(),'film',[(0,31)],[],{},[],self.folder,False)

    def test_short_audio_tail_and_peaks(self):
        voice=np.zeros((31*SPF,2),dtype=np.float32)
        voice[:SPF]=.43
        mix(self.folder,self.p,voice,None,False)
        with wave.open(str(self.folder/'public/mix.wav')) as file:
            self.assertEqual(file.getnframes(),31*SPF)
            self.assertEqual(file.getframerate(),48000)
            data=np.frombuffer(file.readframes(31*SPF),dtype='<i2')
            self.assertLess(np.abs(data).max(),27000)
            self.assertGreater(np.std(data),0)


if __name__=='__main__':unittest.main()
