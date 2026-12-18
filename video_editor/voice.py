"""Local, consent-based reference conditioning. No voice data leaves this machine."""
import argparse
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import wave
import numpy as np
from .media import LOCAL, digest, run, write_json

ROOT=Path(__file__).resolve().parents[1]
STORE=ROOT/'.cache/voice'
RUNTIME=STORE/'runtime'
MODEL=STORE/'sherpa-onnx-pocket-tts-2026-01-26'
PERSONAL=STORE/'personal'
PROFILE=PERSONAL/'profile.json'
CREDIT='Kyutai Pocket TTS, ONNX export by KevinAHM, CC BY 4.0. https://huggingface.co/kyutai/pocket-tts'
FILES=['lm_flow.onnx','lm_main.onnx','encoder.onnx','decoder.onnx','text_conditioner.onnx','vocab.json','token_scores.json']


def config(gain=0,bass=0,treble=0,compress=True,noise=False,spatial=0,rate=.1):
    values=dict(gain=float(gain),bass=float(bass),treble=float(treble),compress=bool(compress),
                noise=bool(noise),spatial=float(spatial),rate=float(rate))
    for k,low,high in [('gain',-24,18),('bass',-12,12),('treble',-12,12),('spatial',0,100),('rate',.03,.8)]:
        if not low<=values[k]<=high:raise ValueError('Invalid audio control '+k)
    return values


def filters(settings):
    s=config(**settings)
    chain=['aresample=48000','aformat=channel_layouts=stereo','highpass=f=72']
    if s['noise']:chain.append('afftdn=nr=8:nf=-40')
    chain.extend([f"bass=g={s['bass']}:f=130",f"treble=g={s['treble']}:f=4800"])
    if s['compress']:chain+=['acompressor=threshold=0.10:ratio=2.7:attack=10:release=140:makeup=1.6']
    chain.append(f"volume={s['gain']}dB")
    if s['spatial']:
        depth=s['spatial']/100
        chain+=[f"apulsator=mode=sine:amount={depth*.88}:hz={s['rate']}:offset_r=0.5",
                f"stereowiden=delay=16:feedback={.15*depth}:crossfeed={.08*depth}:drymix=1"]
    chain.append('alimiter=limit=0.87:level=0:latency=1')
    return ','.join(chain)


def polish(source,output,settings):
    run(['ffmpeg','-v','error','-nostdin',*LOCAL,'-i',str(Path(source).resolve(strict=True)),'-map','0:a:0',
         '-vn','-af',filters(settings),'-ar','48000','-ac','2','-c:a','pcm_s16le',str(output)])


def profile():
    if not PROFILE.is_file():raise ValueError('Record or select your own clean voice in the Voice tab first.')
    meta=json.loads(PROFILE.read_text())
    if not meta.get('confirmed') or not meta['sha256'].isalnum():raise ValueError('Invalid voice reference')
    path=PERSONAL/(meta['sha256']+'.wav')
    if not path.is_file() or digest(path)!=meta['sha256']:raise ValueError('Voice reference changed. Enroll again.')
    return path


def enroll(path,confirmed):
    if not confirmed:raise ValueError('Confirm you have rights to the speaker’s voice.')
    PERSONAL.mkdir(exist_ok=True,parents=True,mode=0o700)
    path=Path(path).resolve(strict=True)
    # Keep an untouched short mono excerpt. Avoid music, effects and spatial filtering on the reference.
    raw=run(['ffmpeg','-nostdin','-v','error',*LOCAL,'-i',str(path),'-t','30','-map','0:a:0','-vn',
             '-af','highpass=f=70','-ar','24000','-ac','1','-f','s16le','-'])
    x=np.frombuffer(raw,dtype='<i2').astype('float32')/32768
    if len(x)<24000*4:raise ValueError('Use at least four seconds of clear speech, ideally 8–15 seconds.')
    block=2400
    rms=np.sqrt((x[:len(x)//block*block].reshape(-1,block)**2).mean(axis=1))
    width=min(110,len(rms))
    voiced=(rms>max(.002,np.percentile(rms,85)*.12)).astype(float)
    scores=np.convolve(voiced,np.ones(width),'valid')
    start=int(np.argmax(scores))*block
    if scores.max()<width*.42:raise ValueError('Too much silence. Record a clean single speaker.')
    excerpt=x[start:start+width*block]
    if np.mean(abs(excerpt)>.995)>.015:raise ValueError('Clipping detected. Lower the microphone gain and record again.')
    excerpt*=.86/max(float(np.max(abs(excerpt))),.001)
    with TemporaryDirectory(dir=PERSONAL) as tmp:
        wav=Path(tmp)/'sample.wav'
        with wave.open(str(wav),'wb') as f:
            f.setparams((1,2,24000,0,'NONE','not compressed'))
            f.writeframes((excerpt*32767).round().astype('<i2').tobytes())
        key=digest(wav)
        wav.chmod(0o600)
        wav.replace(PERSONAL/(key+'.wav'))
    write_json(PROFILE,dict(sha256=key,confirmed=True,seconds=len(excerpt)/24000,start=start/24000,
                           created=datetime.now().isoformat(),source_name=path.name))
    return profile()


def speak(lines,destinations):
    if not lines or len(lines)!=len(destinations):raise ValueError('Invalid narration segments.')
    ref=profile()
    if not (RUNTIME/'sherpa_onnx').is_dir() or not all((MODEL/f).is_file() for f in FILES):
        raise ValueError('The verified local Pocket TTS package is incomplete.')
    from .capabilities import verify_studio_runtime
    runtime=verify_studio_runtime('pocket-tts-local')
    sys.path.insert(0,str(RUNTIME))
    import sherpa_onnx as sh
    if sh.__version__!=runtime['version']:raise ValueError('Unexpected voice runtime version')
    pocket=sh.OfflineTtsPocketModelConfig(*(str(MODEL/f) for f in FILES))
    cfg=sh.OfflineTtsConfig(model=sh.OfflineTtsModelConfig(pocket=pocket,num_threads=2,provider='cpu'))
    if not cfg.validate():raise ValueError('Invalid Pocket TTS model config')
    engine=sh.OfflineTts(cfg)
    params=sh.GenerationConfig()
    with wave.open(str(ref)) as f:
        params.reference_sample_rate=f.getframerate()
        params.reference_audio=(np.frombuffer(f.readframes(f.getnframes()),dtype='<i2').astype('float32')/32768).tolist()
    params.num_steps=4
    for i,(line,path) in enumerate(zip(lines,destinations)):
        if not line.strip() or len(line)>600:raise ValueError('Enter 1–600 characters per voice take.')
        print(f'Local personal narration • take {i+1} of {len(lines)}',flush=True)
        audio=engine.generate(line,params)
        samples=np.asarray(audio.samples,dtype='float32')
        if not len(samples) or not np.all(np.isfinite(samples)) or np.max(abs(samples))<.002:
            raise ValueError('The local voice model produced no usable speech.')
        with wave.open(str(path),'wb') as f:
            f.setparams((1,2,audio.sample_rate,0,'NONE','not compressed'))
            f.writeframes((np.clip(samples,-1,1)*32767).astype('<i2').tobytes())


KOKORO_CREDIT='Kokoro 82M English v0.19, Apache 2.0. https://huggingface.co/hexgrad/Kokoro-82M · sherpa-onnx int8.'


def render_takes(lines,folder,engine='mine'):
    # Keep ONNX Runtime separate from Whisper/RVM to avoid native library conflicts.
    write_json(folder/'script.json',lines)
    if engine=='kokoro':
        from .capabilities import verify_studio_runtime
        verify_studio_runtime('kokoro-local')
        cmd=[str(ROOT/'.cache/creative/kokoro/bin/python'),'-I',str(ROOT/'video_editor/kokoro_worker.py'),str(folder.resolve())]
    elif engine=='mine':cmd=[sys.executable,'-m','video_editor.voice','--takes',str(folder.resolve())]
    else:raise ValueError('Unknown voice')
    result=subprocess.run(cmd,cwd=ROOT)
    if result.returncode:raise ValueError('Local speech synthesis failed. No other speaker was substituted.')
    (folder/'voice-credit.txt').write_text(KOKORO_CREDIT if engine=='kokoro' else CREDIT+'\nSynthetic narration made from an enrolled voice.\n')


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--takes',required=True,type=Path)
    args=parser.parse_args()
    folder=args.takes.resolve(strict=True)
    lines=json.loads((folder/'script.json').read_text())
    if not isinstance(lines,list):raise ValueError('Expected a list of voice lines.')
    speak(lines,[folder/str(i+1)/'speech.wav' for i in range(len(lines))])

MIX=STORE/'studio-settings.json'


def settings():
    return config(**json.loads(MIX.read_text())) if MIX.is_file() else config()


def save_mix(values):
    STORE.mkdir(exist_ok=True,parents=True,mode=0o700)
    write_json(MIX,config(**values))


def forget():
    """Only remove the studio's derived references. Never follow an input path."""
    if PERSONAL.is_symlink():raise ValueError('Unexpected profile directory')
    PROFILE.unlink(missing_ok=True)
    import re
    for path in PERSONAL.glob('*.wav'):
        if re.fullmatch('[a-f0-9]{64}\\.wav',path.name):path.unlink()


def capture(proc,target,meter):
    """Continuously save a dry mono WAV. Peak is measured on the raw mic, before effects."""
    samples=0
    with wave.open(str(target),'wb') as f:
        f.setparams((1,2,48000,0,'NONE','not compressed'))
        while data:=proc.stdout.read(4800):
            f.writeframesraw(data)
            samples+=len(data)//2
            peak=np.max(np.abs(np.frombuffer(data,dtype='<i2').astype('float32')))/32768
            meter(round(max(-60,20*np.log10(max(peak,.00001))),1),samples/48000)
    if proc.wait()!=0 or samples<2400:raise ValueError('No audio captured. Check your microphone and desktop input permissions.')
    return target
