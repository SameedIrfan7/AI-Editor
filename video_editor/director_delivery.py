"""Offline review, frame sheet, editable FilmCraft sequence and decoded delivery checks."""
import csv
import html
import json
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
import zipfile
from . import filmcraft as fc
from .media import LOCAL,inspect,run,write_json
from .plan import FPS,validate


def clock(f):
    ms=round(f*1000/FPS)
    return f'{ms//3600000:02}:{ms//60000%60:02}:{ms//1000%60:02}.{ms%1000:03}'


def safe(value):
    return "'"+value if isinstance(value,str) and value.lstrip().startswith(('=','+','-','@')) else value


def sheets(folder,p):
    cues=['WEBVTT','']
    active={}
    for cap in p['captions']:
        cues += [clock(cap['start'])+' --> '+clock(cap['end']),
                 html.escape(' '.join(w['text'] for w in cap['words'])),'']
        for word in cap['words']:
            for f in range(word['start'],word['end']):active[f]=word['text']
    (folder/'captions.vtt').write_text('\n'.join(cues)+'\n')
    with (folder/'timing.csv').open('w',newline='') as stream:
        writer=csv.writer(stream)
        writer.writerow(['frame','time','scene','scene frame','line','design','media','cue','spoken word'])
        for i,s in enumerate(p['scenes'],1):
            for f in range(s['start'],s['end']):
                writer.writerow([f,clock(f),i,f-s['start'],safe(s['line']),s['look'],s.get('file',''),
                                 s['sound'] if f==s['start'] else '',safe(active.get(f,''))])
    payload={k:p[k] for k in ('frames','scenes','captions','fps')}
    template=Path(__file__).with_name('director_review.html').read_text()
    if (folder/'frames.zip').is_file():
        template=template.replace('<details>','<a href="frames.zip" download>All frames</a><details>')
    (folder/'review.html').write_text(template.replace('__DATA__',json.dumps(payload).replace('<','\\u003c')))


def archive(folder,frames):
    with TemporaryDirectory(dir=folder) as tmp:
        run(['ffmpeg','-v','error','-nostdin',*LOCAL,'-i',str(folder/'video.mp4'),'-fps_mode','passthrough',
             '-start_number','0','-q:v','2',str(Path(tmp)/'%07d.jpg')])
        images=sorted(Path(tmp).glob('*.jpg'))
        if len(images)!=frames:raise ValueError('Wrong frame count in still archive.')
        with zipfile.ZipFile(folder/'frames.zip','x',allowZip64=True) as output:
            for path in images:output.write(path,path.name)
            output.write(folder/'timing.csv','timing.csv')


def timeline(folder,p,exe,src):
    cuts=[dict(track='V1',operation='cut',source_id=src['id'],at=s['start'],source_in=s['start'],
               source_out=s['end'],purpose=s['line']) for s in p['scenes']]
    plan=dict(schema_version=1,planner='qwen-remotion',brief=p['brief'],theme=None,time_base='1/30',
              duration_frames=p['frames'],width=p['width'],height=p['height'],sources=[src],timeline=cuts,
              references=[],captions=[],stock_credits=[],preflight=dict(renderer_id='remotion-local',models_used=p['models']))
    validate(plan,[src])
    write_json(folder/'edit-plan.json',plan)
    project=folder/'timeline.fcproj'
    cli=[exe,'--data-dir',str(folder/'filmcraft-data'),'--compact']
    stems=['foreground','music','effects']
    files=[src['path'],*(str(folder/(name+'.wav')) for name in stems)]
    _,imports=fc.commands([*cli,'--save-as',str(project)],[
        ('file.newSequence',dict(name='Director',width=p['width'],height=p['height'],fps=FPS,video=2,audio=3)),
        ('file.import',dict(paths=files))])
    if imports['errors'] or len(imports['items'])!=4:raise ValueError('FilmCraft could not import all tracks.')
    items=imports['items']
    jobs=[]
    for s in p['scenes']:
        jobs.append(('timeline.place',dict(item=items[0],frame=s['start'],sourceIn=s['start']*fc.TICKS,
                    duration=(s['end']-s['start'])*fc.TICKS,track='V1',insert=False,video=True,audio=False)))
    for i,name in enumerate(stems,1):
        jobs.append(('timeline.setTrack',dict(track=f'A{i}',name=name.capitalize())))
        jobs.append(('timeline.place',dict(item=items[i],frame=0,sourceIn=0,duration=p['frames']*fc.TICKS,
                     track=f'A{i}',insert=False,video=False,audio=True)))
    fc.commands([*cli,'--project',str(project),'--save'],jobs)
    seq=json.loads(run([*cli,'--project',str(project),'inspect','sequence']))
    write_json(folder/'sequence.json',seq)
    expected=[(s['start'],s['end']-s['start'],s['start']) for s in p['scenes']]
    actual=[(c['startFrame'],c['durationFrames'],c['sourceIn']//fc.TICKS) for c in seq['video'][0]['items']]
    if (seq['durationFrames']!=p['frames'] or actual!=expected or len(seq['audio'])!=3 or
        any(a['muted'] or sum(c['durationFrames'] for c in a['items'])!=p['frames'] for a in seq['audio'])):
        raise ValueError('FilmCraft reopened with mismatched cuts or audio.')


def finish(folder,p,exe,zip_frames):
    print('Checking decoded picture, audio, captions and FilmCraft tracks',flush=True)
    src=inspect(folder/'video.mp4','raw')
    vid,aud=src['video'],src['audio']
    if (not vid or not aud or vid['codec_name']!='h264' or aud['codec_name']!='aac' or
            (vid['width'],vid['height'])!=(p['width'],p['height']) or abs(src['duration']*FPS-p['frames'])>.1):
        raise ValueError('Unexpected video dimensions, duration or streams.')
    check=subprocess.run(['ffmpeg','-hide_banner','-nostats','-xerror',*LOCAL,'-i',src['path'],
             '-vf','blackdetect=d=0.35:pix_th=0.035','-af','silencedetect=n=-48dB:d=0.65,ebur128=peak=true:framelog=verbose',
             '-f','null','-'],capture_output=True,text=True)
    log=check.stderr
    (folder/'decode.log').write_text(log)
    if check.returncode:raise ValueError('Export decode error. See decode.log.')
    findings=[]
    for kind,t in re.findall(r'(black_start|silence_start):\s*([0-9.]+)',log):
        findings.append(f'{t}s • {kind.replace("_start","")} detected')
    peaks=re.findall(r'Peak:\s+([\d.-]+) dBFS',log)
    if peaks and float(peaks[-1])>-.5:findings.append('Master • true peak above −0.5 dBTP')
    if p['speech'] and p['caption_request'] and not p['captions']:findings.append('0s • no English words recognized')
    for scene in p['scenes']:
        if scene.get('subject') and scene.get('file','').endswith('.png'):
            findings.append(f"{clock(scene['start'])} • Check the generated still against the requested subject, {scene['subject']}")
    sheets(folder,p)
    timeline(folder,p,exe,src)
    from .picture_check import finish_extras
    try:
        picture=finish_extras(folder,p)
        for start,end in picture['near_static_ranges']:
            findings.append(f'{start/FPS:.2f}s • near-static picture until {end/FPS:.2f}s')
        additional=dict(otio_reopened=True,checked_picture_frames=picture['frames'],aligned_cues=picture['aligned_cues'])
    except (ImportError,OSError,ValueError,subprocess.CalledProcessError) as error:
        findings.append('Supplementary picture or timeline check unavailable • '+str(error))
        additional=dict(otio_reopened=False)
    if zip_frames:
        archive(folder,p['frames'])
        sheets(folder,p)
    report={'frames':p['frames'],'models':p['models'],'renderer':'remotion-local','true_peak_dbtp':peaks[-1] if peaks else None,
            'sample_rate':aud['sample_rate'],'filmcraft_reopened':True,'needs_review':findings,
            'review':'Automated decode and timeline checks. Inspect visual choices and word alignment in review.html.',
            'offline':True,'stock':False,'published':False}
    report.update(additional)
    write_json(folder/'checks.json',report)
    for note in findings:print('Needs review • '+note,flush=True)
