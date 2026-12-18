"""Frame-locked stereo score and editable source, music and effects tracks."""
import re
import wave
import numpy as np
from .media import LOCAL, inspect, run, write_json
from .plan import FPS

RATE = 48000
SPF = RATE // FPS
TAU = np.pi*2


def audio(path, frames, loop=False):
    raw = run(['ffmpeg','-nostdin','-v','error', *(['-stream_loop','-1'] if loop else []),
               *LOCAL,'-i',str(path),'-t',str(frames/FPS),'-map','0:a:0','-af','aresample=async=1:first_pts=0',
               '-ar',str(RATE),'-ac','2','-f','f32le','-'])
    data = np.frombuffer(raw,dtype='<f4').reshape(-1,2)[:frames*SPF]
    return np.pad(data,((0,frames*SPF-len(data)),(0,0)))


def scripted_words(line,recognized):
    # Restore proper nouns when Whisper split them but the exact letters agree.
    normalize=lambda text:re.sub(r'[^a-z0-9]','',text.lower())
    result=[]
    i=0
    for token in line.split():
        target=normalize(token)
        start=i
        letters=''
        while len(letters)<len(target) and i<len(recognized):
            letters+=normalize(recognized[i]['text'])
            i+=1
        if not target or letters!=target:return recognized
        result.append(dict(text=token,start=recognized[start]['start'],end=recognized[i-1]['end']))
    return result if i==len(recognized) else recognized


def narrate(folder, scenes, voice, analyzer):
    """One local speech take per line. Never embed arbitrary text in a filter graph."""
    takes = folder/'narration'
    takes.mkdir()
    start = 0
    words = []
    clips = []
    lines=[s.get('narration',s['line']) for s in scenes]
    for i,line in enumerate(lines,1):
        take=takes/str(i)
        take.mkdir()
        (take/'line.txt').write_text(line)
    if voice in ('mine','kokoro'):
        from .voice import render_takes
        render_takes(lines,takes,voice)
    for i,scene in enumerate(scenes):
        take=takes/str(i+1)
        if voice not in ('mine','kokoro'):
            run(['ffmpeg','-v','error','-nostdin','-f','lavfi','-i',f'flite=textfile=line.txt:voice={voice}',
                 '-ar',str(RATE),'-ac','2','speech.wav'],cwd=take)
        src = inspect(take/'speech.wav','raw')
        frames = int(np.ceil(src['duration']*FPS))+9
        if voice=='mine':
            from .voice import polish, settings
            polish(take/'speech.wav',take/'processed.wav',settings())
            clip=audio(take/'processed.wav',frames)
        else:clip=audio(src['path'],frames)
        clips.append(clip)
        for w in scripted_words(lines[i],analyzer.words(src)):
            words.append(dict(w,start=w['start']+start/FPS,end=w['end']+start/FPS))
        scene.update(start=start,end=start+frames)
        start += frames
    return np.concatenate(clips),words


def save(path, data):
    with wave.open(str(path),'wb') as dst:
        dst.setparams((2,2,RATE,0,'NONE','not compressed'))
        for start in range(0,len(data),RATE):
            dst.writeframes((np.clip(data[start:start+RATE],-1,1)*32767).round().astype('<i2').tobytes())


def place(track, frame, mono, pan=0):
    start = frame*SPF
    if start >= len(track) or start+len(mono)<=0:return
    x = mono[max(0,-start):len(track)-start]
    if not len(x): return
    track[max(0,start):max(0,start)+len(x)] += x[:,None]*np.sqrt([1-pan,1+pan])


def score(track, total):
    chords = [(36.71,55,73.42,110,164.81,174.61),(29.14,58.27,87.31,116.54,146.83,174.61),
              (43.65,65.41,87.31,130.81,164.81,220),(32.70,49,65.41,98,146.83,164.81)]
    for bar in range(0,total,60):
        chord = chords[(bar//60)%4]
        t = np.arange(3*RATE)/RATE
        for j,hz in enumerate(chord):
            env = np.minimum(1,t/(.14+.078*j))*np.minimum(1,3-t)**2
            phase = TAU*t*hz
            pad = np.sin(phase)+.39*np.sin(phase*2.002)+.14*np.sin(phase*2.994+.3*np.sin(7*t))
            place(track,bar,env*pad*(.14 if j<2 else .07),(-1)**j*j/9)
        for j in range(4):
            hz=chord[[3,4,5,4][j]]*(4 if j==2 else 2)
            p=TAU*hz*t
            key=(np.sin(p)+.43*np.sin(2.002*p)+.13*np.sin(3.008*p))*np.exp(-3*t)*np.minimum(1,160*t)
            place(track,bar+15*j,key*(.09+.055*bar/total),(-1)**j*.46)
            place(track,bar+15*j+11,key*.034,(-1)**(j+1)*.7)


def effect(track, frame, kind, index):
    """Twenty-one deterministic variations, including reverse sweeps ending on cuts."""
    if kind=='none':return
    variant = index%3
    scale = [1,.8,1.25][variant]
    t = np.arange(int(1.6*RATE))/RATE
    p = TAU*t*scale
    rng = np.random.default_rng(170+index)
    noise = rng.normal(0,.35,len(t))
    if kind in ('rise','sweep'):
        T = .41 if kind=='sweep' else 1.04
        frame -= round(T*FPS)
        env = np.exp(-np.abs(t-T)*np.where(t<T,4/T,11))
        x = env*(np.convolve(noise,np.ones(14)/5,'same')+.1*np.sin(p*(80+220*t)))
    elif kind in ('impact','pulse'):
        x = (np.sin(p*49+26*(1-np.exp(-38*t)))+.32*np.sin(p*92))*np.exp(-t*(5 if kind=='impact' else 11))
        x += noise*np.exp(-t*42)
    elif kind=='click':
        x = (noise+np.sin(p*1260)*.45)*np.exp(-85*t)
    else:
        x = sum(np.sin(p*hz)*np.exp(-t*(3+j))*.32 for j,hz in enumerate([523,784,1048,2102]))
        if kind=='spark': x *= np.sin(p*4)**2*np.exp(-t*4)
    place(track,frame,x*np.minimum(1,400*t)*.2,(-1)**index*.19)


def mix(folder, project, voice, music, silent):
    frames = project['frames']
    bed = np.zeros_like(voice)
    fx = np.zeros_like(voice)
    cinematic=bool(project.get('story') or re.search(r'(?i)cinema|drama|trailer|launch|orchestra|epic',project.get('brief','')))
    if music:
        bed = audio(music,frames,True)
        bed *= min(12,.13/max(.001,float(np.sqrt(np.mean(bed**2)))))
    elif not silent:
        if cinematic:
            from .cinematic import compose
            compose(bed,project)
        else:score(bed,frames)
    events = []
    for i,s in enumerate(project['scenes']):
        if not silent: effect(fx,s['start'],s['sound'],i)
        events.append(dict(frame=s['start'],cue='none' if silent else s['sound'],variant=i%3))
    rms = np.sqrt(np.mean(voice.reshape(frames,-1)**2,axis=1))
    if rms.max()>.0001:
        voice *= min(6,.145/max(.001,float(np.percentile(rms,92))),.81/np.max(np.abs(voice)))
    # Anticipate the next word by 100 ms, release gradually.
    gain = np.ones(frames)
    for i,r in enumerate(rms):
        if r>.007: gain[max(0,i-3):i+7] = .27
    gain = np.convolve(np.pad(gain,4,mode='edge'),np.ones(9)/9,'valid')
    gain *= np.minimum(1,np.arange(frames,0,-1)/min(22,frames))
    for i in range(frames):
        sl = slice(i*SPF,(i+1)*SPF)
        ramp = np.linspace(gain[i],gain[i+1] if i+1<frames else 0,SPF)[:,None]
        bed[sl] *= ramp*.74
        fx[sl] *= np.sqrt(ramp)
    master = voice+bed+fx
    scale = min(1.65, .81/max(.001,*(np.max(np.abs(a)) for a in [voice,bed,fx,master])))
    for name,track in [('foreground',voice),('music',bed),('effects',fx),('mix',master)]:
        track *= scale
        save((folder/'public' if name=='mix' else folder)/(name+'.wav'),track)
    write_json(folder/'audio-manifest.json',dict(sample_rate=RATE,frames=frames,events=events,
               bed=str(music) if music else 'off' if silent else 'original cinematic • 120 BPM' if cinematic else 'original • 120 BPM',ducked_frames=int((gain<.5).sum()),
               peak_dbfs=round(float(20*np.log10(max(1e-7,np.max(np.abs(master))))),2)))
