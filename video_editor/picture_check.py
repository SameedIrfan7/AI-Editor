"""Frame-based picture checks for local exports and source inspection."""
import json
from pathlib import Path
import subprocess
from .media import LOCAL,write_json

ROOT=Path(__file__).resolve().parents[1]
OTIO=ROOT/'.cache/creative/otio/bin/python'


def measure(path,expected):
    import cv2
    import numpy as np
    import scenedetect
    from scenedetect import FrameTimecode
    from scenedetect.detectors import AdaptiveDetector
    if cv2.__version__!='4.13.0' or scenedetect.__version__!='0.7.4':raise ValueError('Unverified picture analysis versions.')
    cv2.setNumThreads(1)
    detector=AdaptiveDetector(min_scene_len=12,min_content_val=11,adaptive_threshold=2.7)
    stamps=[];holds=[];prev=None;hold=None;frames=0;detail=[];brightness=[]
    args=['ffmpeg','-nostdin','-v','error',*LOCAL,'-i',str(path),'-map','0:v:0','-an','-vf',
          'scale=216:216:force_original_aspect_ratio=decrease,pad=216:216:(ow-iw)/2:(oh-ih)/2:color=black',
          '-pix_fmt','bgr24','-threads','1','-f','rawvideo','-']
    with subprocess.Popen(args,stdout=subprocess.PIPE) as proc:
        while raw:=proc.stdout.read(216*216*3):
            if len(raw)!=216*216*3:raise ValueError('Short frame during picture inspection')
            bgr=np.frombuffer(raw,dtype='uint8').reshape(216,216,3)
            gray=cv2.cvtColor(bgr,cv2.COLOR_BGR2GRAY)
            stamps.extend(int(t.frame_num) for t in detector.process_frame(FrameTimecode(frames,30.),bgr))
            brightness.append(round(float(gray.mean()),2))
            detail.append(round(float(cv2.Laplacian(gray,cv2.CV_32F).var()),2))
            if prev is not None and cv2.absdiff(gray,prev).mean()<.08:
                if hold is None:hold=frames-1
            elif hold is not None:
                if frames-hold>=45:holds.append([hold,frames])
                hold=None
            prev=gray
            frames+=1
        if hold is not None and frames-hold>=45:holds.append([hold,frames])
        if proc.wait() or frames!=expected:raise ValueError(f'Unexpected decoded frame count {frames}, expected {expected}.')
    return dict(frames=frames,opencv=cv2.__version__,pyscenedetect=scenedetect.__version__,
                visual_changes=stamps,near_static_ranges=holds,proxy_luma=brightness,proxy_detail=detail)


def finish_extras(folder,p):
    report=measure(folder/'video.mp4',p['frames'])
    starts=[s['start'] for s in p['scenes']]
    report['planned_starts']=starts
    audio=json.loads((folder/'audio-manifest.json').read_text())
    report['aligned_cues']=starts==[e['frame'] for e in audio['events']]
    report['offset_from_120_bpm_grid']=[min(n%15,15-n%15) for n in starts] if '120 BPM' in audio['bed'] else []
    if not report['aligned_cues']:raise ValueError('Scene and sound cue timestamps disagree.')
    write_json(folder/'picture-check.json',report)
    if not OTIO.is_file():raise ValueError('OpenTimelineIO environment missing')
    subprocess.run([str(OTIO),'-I',str(ROOT/'video_editor/otio_export.py'),str(folder.resolve())],check=True)
    return report
