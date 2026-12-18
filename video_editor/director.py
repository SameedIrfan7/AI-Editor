"""User-facing local creator. Models return only validated data, never executable code."""
import colorsys
import json
from pathlib import Path
import re
import shutil
import subprocess

from . import filmcraft, studio
from .capabilities import available_capabilities, load_registry
from .media import Analyzer, LOCAL, IMAGES, default_model, digest, display_size, inspect, run, write_json
from .remotion import PROJECT
from .plan import FPS, frame_count
from .rhythm import music_hits

ROOT=PROJECT.parent
MODELS=ROOT/'.cache/models'
SD=ROOT/'.cache/runtime/sd-f036d77/sd-cli'
VULKAN=ROOT/'.cache/runtime/sd-f036d77-vulkan/sd-cli'
WEIGHTS=MODELS/'stable-diffusion-v1-5-Q4_0.gguf'
SKILLS={'plan-editorial-cut':'scene timing', 'manage-creative-assets':'local file matching',
        'remotion-video':'animated scenes', 'design-video-graphics':'floating white word captions',
        'design-video-sound':'ducked music and timed cues','verify-media-delivery':'decode and reopen timeline'}


def register(commands):
    commands.add_parser('studio',help='Open the local Qwen + Remotion creator')
    create=commands.add_parser('create',help='Create a Remotion film from a brief or enhance your videos')
    create.add_argument('--brief',default='')
    create.add_argument('--review-plan',action='store_true',help='Save the editable proposal, then ask before starting Remotion')
    create.add_argument('--reference',type=Path,help='Re-author an existing film using its full visual index and grounded titles')
    create.add_argument('--media',action='append',type=Path,default=[],help='Primary videos in order, or folder')
    create.add_argument('--assets',action='append',type=Path,default=[],help='Local B-roll images, videos or folder')
    create.add_argument('--voice',choices=['off','mine','kokoro','slt','rms'],default='off')
    create.add_argument('--duration',type=float,help='Seconds. For narration this determines the initial scene count.')
    create.add_argument('--aspect',choices=['auto','9:16','16:9','1:1'],default='auto')
    create.add_argument('--accent',default='auto',help='auto or #RRGGBB')
    create.add_argument('--no-captions',action='store_true')
    create.add_argument('--generate',action='store_true',help='Make missing stills with local SD 1.5')
    create.add_argument('--presenter',action='store_true',help='Use the foreground matte of each presenter clip')
    create.add_argument('--logo',type=Path)
    sound=create.add_mutually_exclusive_group()
    sound.add_argument('--music',type=Path)
    sound.add_argument('--no-score',action='store_true',help='Original audio or narration only')
    redo=commands.add_parser('rebuild',help='Render corrected local captions and scene graphics without new inference')
    redo.add_argument('--corrections',type=Path,help='Corrected director.json')
    redo.add_argument('--project',type=Path,required=True,help='A previous creator output folder')
    for sub in (create,redo):
        sub.add_argument('--draft',action='store_true',help='Half-resolution proof')
        sub.add_argument('--frames-zip',action='store_true',help='Also archive every frame as JPEG')
        sub.add_argument('--out',required=True,type=Path)


def check_runtime(speech):
    ids={t['id'] for t in available_capabilities(load_registry())[0]}
    missing=(set(SKILLS)|{'ffmpeg'}|({'faster-whisper'} if speech else set()))-ids
    if missing: raise ValueError('Unavailable local capabilities: '+', '.join(sorted(missing)))
    reg=json.loads((PROJECT/'renderer.json').read_text())
    version=json.loads((PROJECT/'node_modules/remotion/package.json').read_text())['version']
    if reg['id']!='remotion-local' or reg['status']!='installed' or version!=reg['version'] or not shutil.which('node'):
        raise ValueError('The pinned local Remotion renderer is unavailable.')
    exe=filmcraft.locate()
    if not exe: raise ValueError('FilmCraft 0.6.0 is required for an editable timeline.')
    return exe


def video_proxy(src,path,frames,loop=False):
    # Normalize rotation, frame rate, codec and pixel aspect. Never mutate the original.
    run(['ffmpeg','-v','error','-nostdin',*(['-stream_loop','-1'] if loop else []),*LOCAL,'-i',src['path'],
         '-map',f'0:{src["video"]["index"]}','-an','-vf',
         'fps=30,scale=1920:1920:force_original_aspect_ratio=decrease:force_divisible_by=2:reset_sar=1,tpad=stop_mode=clone:stop_duration=1',
         '-frames:v',str(frames),'-c:v','libx264','-preset','veryfast','-crf','16','-pix_fmt','yuv420p',
         '-threads','3','-movflags','+faststart',str(path)])


def accent(image, fallback):
    """Retain a prominent hue from the displayed image, lift it against the caption scrim."""
    thumb=image.convert('RGB').resize((48,48))
    colors=thumb.quantize(colors=10).convert('RGB').getcolors()
    options=[]
    for count,rgb in colors:
        h,s,v=colorsys.rgb_to_hsv(*(x/255 for x in rgb))
        if s>.18 and v>.18:
            options.append((count*s*v,h))
    if not options:return fallback
    h=max(options)[1]
    sat=.65
    while sat>.25:
        r,g,b=colorsys.hsv_to_rgb(h,sat,1)
        if .2126*r+.7152*g+.0722*b>.71:break
        sat-=.04
    return '#%02x%02x%02x'%tuple(round(255*x) for x in (r,g,b))


def prepare(args,folder,cache):
    import numpy as np
    from PIL import Image, ImageOps
    from .director_audio import audio,narrate,mix,SPF
    from .director_mesh import sculpture
    from .director_plan import asset_paths,plan,timing,spans,sample,insert_window,OllamaClient,PLANNING_MODEL,VISION_MODEL
    from .coverage import index as see
    from .reading import read_frames,logo
    from .creator_profile import preferences
    args.preferences=preferences()
    if args.reference:
        from .story import prepare as reauthor
        return reauthor(args,folder,cache)
    public=folder/'public'
    public.mkdir()
    if args.accent!='auto' and not re.fullmatch(r'#[0-9a-fA-F]{6}',args.accent):
        raise ValueError('Use auto or a color such as #63E8FF.')
    if args.duration is not None and not .5<=args.duration<=3600:raise ValueError('Choose a duration of 0.5 to 3600 seconds.')
    if args.media and args.voice!='off':raise ValueError('Narration is for brief-only videos. Your footage keeps its own audio.')
    if args.presenter and not args.media:raise ValueError('Add a presenter clip to replace its background.')
    if args.generate and not (SD.is_file() and WEIGHTS.is_file()):raise ValueError('Local SD 1.5 and sd-cli are required.')
    if args.presenter and not (MODELS/studio.MODEL).is_file():raise ValueError('Local RVM weights missing.')
    if args.no_score and not (args.voice!='off' or args.media):
        print('No voice or music selected. This will be silent.',flush=True)
    if args.music:
        args.music=args.music.resolve(strict=True)
        if not inspect(args.music,'raw')['audio']:raise ValueError('Choose a music file containing audio.')
    if args.voice in ('slt','rms') and b'flite' not in run(['ffmpeg','-hide_banner','-filters']):
        raise ValueError('Local FFmpeg needs the flite voice filter.')
    if len(args.brief)>6000:raise ValueError('Please limit the brief to 6000 characters.')
    inputs=asset_paths(args.media)
    if args.media and not inputs:raise ValueError('No supported video files found.')
    if not inputs and not args.brief.strip(): raise ValueError('Provide a brief or at least one video.')
    if args.logo:
        write_json(folder/'logo-source.json',logo(args.logo,public/'logo.png'))
    primary={}
    total=0
    for path in inputs:
        src=inspect(path,'raw')
        if not src['video'] or path.suffix.lower() in IMAGES:continue
        frames=frame_count(src['duration'])
        if args.duration: frames=min(frames,round(args.duration*FPS)-total)
        if frames<=0:break
        src.update(start=total,frames=frames,used=frames/FPS)
        primary['V'+str(len(primary)+1)]=src
        total+=frames
    if args.media and not primary:raise ValueError('Choose a video for footage. Add images as related media.')
    if not primary:total=round((args.duration or 18)*FPS)
    if total<2:raise ValueError('Video is too short.')
    assets={}
    for path in asset_paths(args.assets):
        if path in inputs:continue
        src=inspect(path,'raw')
        if src['video']:assets['A'+str(len(assets)+1)]=src
    if args.assets and not assets:raise ValueError('No additional photos or videos in your visual library.')
    sources=dict(**primary,**assets)
    write_json(folder/'sources.json',sources)
    aspect=args.aspect
    if aspect=='auto':
        w,h=display_size(next(iter(primary.values()))) if primary else (9,16)
        aspect='1:1' if .89<w/h<1.12 else '16:9' if w>h else '9:16'
    width,height={'9:16':(1080,1920),'16:9':(1920,1080),'1:1':(1080,1080)}[aspect]
    client=OllamaClient()
    models=[PLANNING_MODEL]+([VISION_MODEL] if sources else [])
    if not set(models)<=client.models():raise ValueError('Local Ollama needs '+', '.join(models))
    words=[]
    spoken=any(s['audio'] for s in primary.values()) or args.voice!='off'
    if spoken:
        analyzer=Analyzer(cache.parent,default_model())
        if not analyzer.model:raise ValueError(analyzer.status)
        for src in primary.values():
            if not src['audio']:continue
            print('Whisper • timing the original speech',flush=True)
            report=analyzer.analyze(src)
            if any('Audio analysis failed' in x for x in report['warnings']):raise ValueError(str(report['warnings']))
            for w in report['words']:
                if w['start']<src['used']:
                    words.append(dict(w,start=w['start']+src['start']/FPS,end=min(w['end'],src['used'])+src['start']/FPS))
    captions=timing(words,total)
    observed=see(client,sources,cache)
    if observed:read_frames(sources,observed,cache)
    for row in observed:
        if row['id'] in primary:
            row['timelineFrame']=primary[row['id']]['start']+row['frame']
    write_json(folder/'observations.json',observed)
    hits=music_hits(args.music,total) if args.music else []
    ranges=spans(total,captions,hits)
    color,scenes=plan(client,args.brief,ranges,captions,assets,observed,cache,bool(primary),args.generate,args.preferences,args.voice!='off')
    from .director_plan import diversify
    diversify(scenes,observed,bool(primary))
    if args.accent!='auto':color=args.accent
    if args.voice!='off':
        print('Local narration • '+('Pocket TTS • personal reference' if args.voice=='mine' else 'Kokoro' if args.voice=='kokoro' else 'FFmpeg Flite'),flush=True)
        foreground,words=narrate(folder,scenes,args.voice,analyzer)
        total=scenes[-1]['end']
        captions=timing(words,total)
    else:
        foreground=np.zeros((total*SPF,2),dtype='float32')
    if primary and not args.presenter:
        for scene in scenes:scene['window']=insert_window(scene,captions,observed)
    if args.no_captions:captions=[]
    print('remotion-local • animated scenes, '+('white floating captions with timed word color' if captions else 'no spoken captions')+
          ' • ffmpeg • '+('foreground only' if args.no_score else 'ducked score and scene cues'),flush=True)
    print(' | '.join(f'{k} for {v}' for k,v in SKILLS.items()),flush=True)
    print('Offline only. No stock search, web video generation, upload or publishing.',flush=True)
    clips=[]
    for key,src in primary.items():
        print(f'Preparing clip {key}',flush=True)
        if src['audio']:
            at=src['start']*SPF
            foreground[at:at+src['frames']*SPF]=audio(src['path'],src['frames'])
        if args.presenter:
            path=public/(key+'.mov')
            studio.matte(src,public,cache,MODELS/studio.MODEL,src['frames']).rename(path)
        else:
            path=public/(key+'.mp4')
            video_proxy(src,path,src['frames'])
        clips.append(dict(start=src['start'],frames=src['frames'],file=path.name))
    gpu=VULKAN.is_file() and Path('/dev/dri/renderD128').exists()
    runtime=VULKAN if gpu else SD
    backend='diffusion=vulkan0,vae=cpu,te=cpu' if gpu else 'cpu'
    fingerprint=digest(WEIGHTS)+digest(runtime) if args.generate else None
    for i,s in enumerate(scenes):
        if args.no_score:s['sound']='none'
        asset=assets.get(s['media'])
        pic=None
        if asset:
            import re as match_re
            terms=set(match_re.findall(r'\w{3,}',s['line'].lower()))
            best=max((r for r in observed if r['id']==s['media']),key=lambda r:len(terms & set(match_re.findall(r'\w{3,}',(r['visible']+' '+' '.join(r.get('text',[]))).lower()))))
            pic=sample(asset,best['seconds'])
            if Path(asset['path']).suffix.lower() in IMAGES:
                s['file']=f'visual-{i}.jpg'
                pic.thumbnail((2400,2400))
                pic.save(public/s['file'],quality=96)
            else:
                s['file']=f'visual-{i}.mp4'
                from .story import excerpt
                excerpt(asset,best,s,public/s['file'])
        elif args.generate:
            print(f'Local SD 1.5 • {backend} • scene {i+1} of {len(scenes)}. This may take several minutes.',flush=True)
            s['file']=f'visual-{i}.png'
            # Low resolution eight-step SD 1.5 previews produced streaks on this runtime.
            # Use the same native-size still for draft and final so the cache can be shared.
            subject=re.sub(r'[^\w .,!?-]',' ',s['subject'])[:100]
            art=(subject+', editorial photograph, sharp focus, side lighting, realistic detail',512,512)
            studio.model_image('scene',public/s['file'],WEIGHTS,runtime,cache/'images',fingerprint,art=art,backend=backend)
            with Image.open(public/s['file']) as generated:pic=generated.convert('RGB')
        if pic is None and primary:
            src=next(v for v in primary.values() if v['start']<=s['start']<v['start']+v['frames'])
            pic=sample(src,(s['start']-src['start'])/FPS)
        s['accent']=accent(pic,color) if args.accent=='auto' and pic is not None else color
    for cap in captions:
        cap['color']=next(s['accent'] for s in scenes if s['start']<=cap['start']<s['end'])
    project=dict(width=width,height=height,frames=total,fps=FPS,clips=clips,scenes=scenes,captions=captions,
                 brief=args.brief,models=models,presenter=args.presenter,narrated=args.voice!='off',
                 logo='logo.png' if args.logo else None,mesh=sculpture(folder/'sculpture.glb',color),
                 color=color,speech=bool(spoken),caption_request=not args.no_captions,beats=hits)
    mix(folder,project,foreground,args.music,args.no_score)
    return project


def validate_project(p):
    from .director_plan import STYLES,CUES
    from .story import TREATMENTS
    def color(value):
        if not re.fullmatch('#[0-9a-fA-F]{6}',str(value)):raise ValueError('Invalid accent.')
    if p['fps']!=30 or type(p['frames'])!=int or p['frames']<=0:raise ValueError('Invalid frame count.')
    if (p['width'],p['height']) not in [(1080,1920),(1920,1080),(1080,1080)]:
        raise ValueError('Invalid project canvas.')
    if p.get('logo') not in (None,'logo.png'):raise ValueError('Invalid logo.')
    end=0
    for scene in p['scenes']:
        if (scene['start']!=end or not isinstance(scene['end'],int) or scene['end']<=end or
            scene['look'] not in (TREATMENTS if p.get('story') else STYLES) or scene['sound'] not in CUES or
            not isinstance(scene['line'],str) or len(scene['line'])>80 or
            ('file' in scene and not re.fullmatch(r'visual-\d+\.(jpg|mp4|png)',scene['file']))):
            raise ValueError('Invalid scene or media ID.')
        if 'window' in scene:
            a,b=scene['window']
            if type(a)!=int or type(b)!=int or not 0<=a<b<=scene['end']-end:
                raise ValueError('Invalid insert timing.')
        color(scene['accent'])
        end=scene['end']
    if end!=p['frames']:raise ValueError('Uncovered frames.')
    at=0
    for clip in p['clips']:
        if not re.fullmatch(r'V\d+\.(mp4|mov)',clip['file']) or clip['start']!=at or clip['frames']<=0:
            raise ValueError('Invalid footage track.')
        at+=clip['frames']
    if p['clips'] and at!=end:raise ValueError('Footage length changed.')
    last=0
    for cap in p['captions']:
        color(cap['color'])
        if not cap['words'] or cap['start']!=cap['words'][0]['start'] or cap['end']!=cap['words'][-1]['end']:
            raise ValueError('Caption and word boundaries disagree.')
        for word in cap['words']:
            if (not isinstance(word['text'],str) or not word['text'].strip() or
                type(word['start'])!=int or type(word['end'])!=int or not last<=word['start']<word['end']<=end):
                raise ValueError('Invalid or overlapping word times.')
            last=word['end']


def restore(previous,folder,corrections=None):
    src=previous.resolve(strict=True)
    p=json.loads((corrections or src/'director.json').read_text())
    validate_project(p)
    (folder/'public').mkdir()
    names={'mix.wav',*(clip['file'] for clip in p['clips']),*(s['file'] for s in p['scenes'] if 'file' in s)}
    if p['logo']:names.add('logo.png')
    for name in ['foreground.wav','music.wav','effects.wav','sources.json','observations.json','audio-manifest.json',
                 'sculpture.glb',*('public/'+n for n in names)]:
        if not (src/name).resolve().is_relative_to(src):raise ValueError('Project asset outside folder.')
        shutil.copyfile(src/name,folder/name)
    for filename in ('creative-checks.json','qwen-decisions.json','logo-source.json','voice-credit.txt'):
        file=src/filename
        if file.is_file() and not file.is_symlink():shutil.copyfile(file,folder/filename)
    return p


def produce(args):
    folder=args.out.resolve()
    if args.out.is_symlink() or folder.exists():raise ValueError('Choose a fresh output directory.')
    cache=args.cache.resolve()/'director'
    cache.mkdir(exist_ok=True,parents=True)
    exe=check_runtime(args.command=='create' and (args.media or args.voice!='off'))
    folder.mkdir(parents=True)
    print('Local project • '+str(folder),flush=True)
    p=prepare(args,folder,cache) if args.command=='create' else restore(args.project,folder,args.corrections)
    validate_project(p)
    if args.command=='create' and args.voice=='mine':
        from .voice import CREDIT
        (folder/'voice-credit.txt').write_text(CREDIT+'\nPersonal synthetic narration.\n')
        p['synthetic_voice']=True
    if args.command=='create' and args.voice=='kokoro':
        from .voice import KOKORO_CREDIT
        (folder/'voice-credit.txt').write_text(KOKORO_CREDIT+'\n')
        p['synthetic_voice']=True
        p['voice_engine']='kokoro'
    write_json(folder/'director.json',p)
    if getattr(args,'review_plan',False):
        print('STUDIO_PLAN_READY',flush=True)
        if input('Render this plan? [y/N] ').lower() not in ('y','yes'):
            print('Proposal saved. Refine this folder to render later.',flush=True)
            return
    shutil.copytree(PROJECT/'public/fonts',folder/'public/fonts')
    shutil.copyfile(PROJECT/'public/grain.png',folder/'public/grain.png')
    rendering={key:value for key,value in p.items() if key not in ('brief','models','beats')}
    if args.draft:
        rendering.update(width=p['width']//2,height=p['height']//2)
    write_json(folder/'render.json',rendering)
    print('Rendering with remotion-local • '+str(p['frames'])+' frames • existing local stereo mix • '+
          str(len(p['captions']))+' caption phrases',flush=True)
    proc=subprocess.run(['node','render.cjs','direct','Director',str(folder/'video.mp4'),str(folder/'render.json')],cwd=PROJECT)
    if proc.returncode:raise ValueError('Local Remotion render failed. Keep this folder and retry with rebuild.')
    from .director_delivery import finish
    finish(folder,dict(p,width=rendering['width'],height=rendering['height']),exe,args.frames_zip)
    print('Complete • '+str(folder/'video.mp4'),flush=True)
