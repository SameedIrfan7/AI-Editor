"""Reference measurements, onset alignment and reversible picture decisions."""

from statistics import median

from .media import LOCAL, run
from .plan import FPS


def reference_style(references):
    shots = [s for ref in references if ref.get('video') for s in ref['analysis']['shots']
             if s['end'] > s['start']]
    if not shots:
        return None
    lengths = [s['end'] - s['start'] for s in shots]
    return {'shots': len(shots), 'median_seconds': round(median(lengths), 3),
            'short_fraction': round(sum(t < 2 for t in lengths) / len(lengths), 3),
            'median_motion': round(median(s['motion'] for s in shots), 2)}


def music_hits(path, frames):
    import numpy as np
    # Decode the same loop used for the bed. One energy sample per timeline frame.
    data = run(['ffmpeg', '-v', 'error', '-nostdin', '-stream_loop', '-1', *LOCAL, '-i', str(path),
                '-t', str(frames / FPS), '-map', '0:a:0', '-ac', '1', '-ar', '6000',
                '-f', 's16le', '-'], timeout=max(60, frames // FPS))
    samples = np.frombuffer(data, dtype='<i2').astype(float)
    size = 6000 // FPS
    energy = np.sqrt(np.mean(samples[:len(samples)//size*size].reshape(-1, size)**2, axis=1))
    novelty = np.maximum(0, np.diff(energy, prepend=0))
    threshold = max(100, np.percentile(novelty, 90), novelty.max() * .12)
    return [i for i in range(1, len(novelty)-1)
            if novelty[i] >= threshold and novelty[i] == max(novelty[max(0, i-4):i+5])]


def sync(plan, hits):
    sources = {s['id']: s for s in plan['sources']}
    cuts = [e for e in plan['timeline'] if e['track'] == 'V1']
    changes = []
    if plan['theme'] or plan['captions']:
        return changes
    for left, right in zip(cuts, cuts[1:]):
        a, b = (sources[e['source_id']] for e in (left, right))
        if a['audio'] or b['audio']:
            continue
        at = right['at']
        for beat in sorted((x for x in hits if abs(x-at) <= 5), key=lambda x: abs(x-at)):
            delta = beat - at
            if not delta:
                break
            end, start = left['source_out'] + delta, right['source_in'] + delta
            if (end > int(a['duration']*FPS) or start < 0 or end-left['source_in'] < FPS
                    or right['source_out']-start < FPS):
                continue
            left['source_out'], right['source_in'], right['at'] = end, start, beat
            changes.append([at, beat])
            break
    for entry in plan['timeline']:
        if entry['operation'] != 'local_broll':
            continue
        at = entry['at']
        length = entry['source_out'] - entry['source_in']
        beat = min(hits, key=lambda x: abs(x-at), default=at)
        if 0 < abs(beat-at) <= 5 and any(
                cut['at'] <= min(beat, at) and max(beat, at)+length <=
                cut['at'] + cut['source_out'] - cut['source_in'] for cut in cuts):
            entry['at'] = beat
            changes.append([at, beat])
    return changes


def moves(plan):
    sources = {s['id']: s for s in plan['sources']}
    changes = {}
    previous = None
    for cut in plan['timeline']:
        if cut['track'] != 'V1':
            continue
        source = sources[cut['source_id']]
        length = cut['source_out'] - cut['source_in']
        if source['audio'] or length < 2 * FPS:
            previous = None
            continue
        shots = [shot for shot in source['analysis']['shots']
                 if shot['start']*FPS < cut['source_out'] and shot['end']*FPS > cut['source_in']]
        at = cut['at']
        if len(shots) == 1 and shots[0]['motion'] < 5:
            changes.setdefault(at, []).append('push')
        if previous and previous['source_id'] != cut['source_id']:
            changes.setdefault(previous['at'], []).append('fade_out')
            changes.setdefault(at, []).append('fade_in')
        previous = cut
    return [{'at': at, 'effects': effects} for at, effects in sorted(changes.items())]
