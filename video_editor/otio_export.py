"""Isolated OpenTimelineIO worker. Inputs are data, all file targets are fixed."""
import json
from pathlib import Path
import sys
import opentimelineio as otio


def interchange(folder):
    if otio.__version__!='0.18.1':raise ValueError('OpenTimelineIO version mismatch')
    p=json.loads((folder/'director.json').read_text())
    total=p['frames']
    R=otio.opentime.RationalTime
    def span(a,b):return otio.opentime.TimeRange(R(a,30),R(b-a,30))
    def ref(name):
        return otio.schema.ExternalReference(target_url=(folder/name).as_uri(),available_range=span(0,total))
    timeline=otio.schema.Timeline(name='AI Editor Studio',global_start_time=R(0,30))
    picture=otio.schema.Track(name='Remotion picture',kind=otio.schema.TrackKind.Video)
    for i,item in enumerate(p['scenes'],1):
        clip=otio.schema.Clip(name=item['line'] or f'Scene {i}',media_reference=ref('video.mp4'),
                              source_range=span(item['start'],item['end']))
        clip.metadata['studio']={k:item[k] for k in ('look','sound','shot','sourceIn','sourceOut') if k in item}
        picture.append(clip)
    timeline.tracks.append(picture)
    for stem in ('foreground','music','effects'):
        audio=otio.schema.Track(name=stem.title(),kind=otio.schema.TrackKind.Audio)
        audio.append(otio.schema.Clip(name=stem,media_reference=ref(stem+'.wav'),source_range=span(0,total)))
        timeline.tracks.append(audio)
    target=str(folder/'timeline.otio')
    otio.adapters.write_to_file(timeline,target)
    check=otio.adapters.read_from_file(target)
    found=[(int(c.source_range.start_time.value),int(c.source_range.duration.value)) for c in check.tracks[0]]
    expected=[(s['start'],s['end']-s['start']) for s in p['scenes']]
    if (len(check.tracks)!=4 or found!=expected or any(track.duration()!=R(total,30) for track in check.tracks)):
        raise ValueError('Interchange timeline mismatch after import.')
    print('OpenTimelineIO • reopened',len(found),'picture cuts and three full-length stems')


if __name__=='__main__':interchange(Path(sys.argv[1]).resolve(strict=True))
