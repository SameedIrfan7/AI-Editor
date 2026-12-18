import sys
from pathlib import Path
import wave
import numpy as np
import json
import sherpa_onnx as sh

STORE=Path(__file__).resolve().parents[1]/'.cache/voice'


def neutral(lines,destinations):
    if sh.__version__!='1.13.8':raise ValueError('Unexpected Kokoro runtime')
    root=STORE/'kokoro-int8-en-v0_19'
    conf=sh.OfflineTtsKokoroModelConfig(model=str(root/'model.int8.onnx'),voices=str(root/'voices.bin'),
        tokens=str(root/'tokens.txt'),data_dir=str(root/'espeak-ng-data'))
    cfg=sh.OfflineTtsConfig(model=sh.OfflineTtsModelConfig(kokoro=conf,num_threads=2,provider='cpu'))
    if not cfg.validate():raise ValueError('Invalid local Kokoro configuration')
    engine=sh.OfflineTts(cfg)
    for i,(line,path) in enumerate(zip(lines,destinations)):
        if not line.strip() or len(line)>600:raise ValueError('Use up to 600 characters per take.')
        print(f'Kokoro • local English narration {i+1} of {len(lines)}',flush=True)
        audio=engine.generate(line,sid=0,speed=1.0)
        samples=np.asarray(audio.samples,dtype='float32')
        if not len(samples) or not np.all(np.isfinite(samples)) or np.max(abs(samples))<.002:
            raise ValueError('No usable Kokoro speech.')
        with wave.open(str(path),'wb') as wav:
            wav.setparams((1,2,audio.sample_rate,0,'NONE','not compressed'))
            wav.writeframes((np.clip(samples,-1,1)*32767).round().astype('<i2').tobytes())



if __name__=='__main__':
    folder=Path(sys.argv[1]).resolve(strict=True)
    lines=json.loads((folder/'script.json').read_text())
    if not isinstance(lines,list) or not lines:raise ValueError('Missing voice takes.')
    neutral(lines,[folder/str(i+1)/'speech.wav' for i in range(len(lines))])
