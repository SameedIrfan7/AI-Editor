"""Headless FilmCraft adapter using the installed 0.6.0 command registry."""

import json
from pathlib import Path
import shutil

from .media import display_size, inspect, run
from .plan import FPS
from .render import slices

TICKS = 254_016_000_000 // FPS


def locate():
    executable = shutil.which('filmcraft-cli')
    if not executable and shutil.which('flatpak'):
        try:
            location = run(['flatpak', 'info', '--show-location', 'ai.storyteller.filmcraft']).decode().strip()
            executable = Path(location) / 'files/bin/filmcraft-cli'
        except ValueError:
            return None
    if executable:
        try:
            if run([str(executable), '--version']).decode().strip() == 'filmcraft-cli 0.6.0':
                return str(executable)
        except (OSError, ValueError):
            pass
    return None


def commands(cli, jobs):
    payload = ''.join(json.dumps({'id': command, 'params': params}) + '\n' for command, params in jobs)
    output = run([*cli, 'run', '-'], input=payload.encode())
    results = [json.loads(line) for line in output.splitlines()]
    if len(results) != len(jobs) or any(not result.get('ok') for result in results):
        raise ValueError('FilmCraft did not complete every registered command.')
    return [result['result'] for result in results]


def export(plan, directory, plates, cache, executable, studio=None, sound_cue=None):
    project = directory / 'timeline.fcproj'
    temp = directory / 'working.fcproj'
    width, height = plan['width'], plan['height']
    sources = {s['id']: s for s in plan['sources']}
    used = list(dict.fromkeys(e['source_id'] for e in plan['timeline']))
    studio = studio or {}
    evidence = plan.get('treatment') == 'thermal-evidence'
    has_stock = any(e['track'] == 'V3'
                    for e in plan['timeline'])
    animations = plan.get('motion_effects', [])
    motion_paths = [str(directory / 'motion' / f'{i:03d}.mp4') for i in range(1, len(animations)+1)]
    paths = list(dict.fromkeys([*motion_paths, *(sources[sid]['path'] for sid in used), *map(str, plates.values()),
                                *map(str, studio.values()),
                                *([sound_cue['path']] if sound_cue else [])]))
    matte_source = inspect(studio['matte'], 'rendered') if studio else None
    host_track, graphic_track = (2, 3) if studio else (1, 2)
    stock_track = graphic_track + 1
    audio_tracks = 3 if studio else 1
    if sound_cue:
        audio_tracks += 1
    cli = [executable, '--data-dir', str(cache), '--compact']
    try:
        _, imported = commands([*cli, '--save-as', str(temp)], [
            ('file.newSequence', {'name': directory.name, 'width': width, 'height': height,
                                  'fps': FPS, 'video': stock_track + 1 if animations else stock_track if has_stock else graphic_track,
                                  'audio': audio_tracks}),
            ('file.import', {'paths': paths}),
        ])
        if imported['errors'] or len(imported['items']) != len(paths):
            raise ValueError(f'FilmCraft rejected some sources: {imported["errors"]}')
        items = dict(zip(paths, imported['items']))
        jobs, visual, expected = [], [], []
        if plates or studio:
            base = plan['timeline'][0]
            source = sources[base['source_id']]
            jobs.append(('timeline.place', {'item': items[source['path']], 'track': 'A1',
                                            'frame': 0, 'insert': False,
                                            'duration': plan['duration_frames'] * TICKS,
                                            'video': False, 'audio': True}))
        if studio:
            length = plan['duration_frames']
            office = items[str(studio['office'])]
            jobs.append(('timeline.place', {'item': office, 'track': 'V1', 'frame': 0, 'insert': False,
                                            'duration': length * TICKS, 'audio': False}))
            expected.append((0, office, 0, 0, length))
            for track, key in enumerate(('music', 'accents'), 2):
                jobs.append(('timeline.place', {'item': items[str(studio[key])], 'track': f'A{track}',
                                                'frame': 0, 'insert': False, 'duration': length * TICKS,
                                                'video': False, 'audio': True}))
        position = 0
        for sid, start, end, layer in slices(plan):
            source = sources[sid]
            path = str(studio['matte']) if studio else source['path']
            placement = {'item': items[path], 'track': f'V{host_track}', 'frame': position, 'insert': False,
                         'sourceIn': start * TICKS, 'duration': (end - start) * TICKS,
                         'audio': bool(source['audio']) and not (plates or studio)}
            visual.append((len(jobs), matte_source or source, None if studio else layer))
            jobs.append(('timeline.place', placement))
            expected.append((host_track - 1, placement['item'], position, start, end - start))
            if layer:
                item = items[str(plates[layer])]
                jobs.append(('timeline.place', {'item': item, 'track': f'V{graphic_track}', 'frame': position,
                                                'insert': False, 'sourceIn': 0, 'duration': (end - start) * TICKS,
                                                'audio': False}))
                expected.append((graphic_track - 1, item, position, 0, end - start))
            position += end - start
        for entry in (e for e in plan['timeline'] if e['track'] == 'V3'):
            source = sources[entry['source_id']]
            placement = {'item': items[source['path']], 'track': f'V{stock_track}', 'frame': entry['at'],
                         'insert': False, 'sourceIn': entry['source_in'] * TICKS,
                         'duration': (entry['source_out'] - entry['source_in']) * TICKS,
                         'audio': False}
            visual.append((len(jobs), source, 'stock'))
            jobs.append(('timeline.place', placement))
            expected.append((stock_track - 1, placement['item'], entry['at'],
                             entry['source_in'], entry['source_out'] - entry['source_in']))
        for path, animation in zip(motion_paths, animations):
            jobs.append(('timeline.place', {'item': items[path], 'track': f'V{stock_track+1}',
                         'frame': animation['at'], 'sourceIn': 0, 'insert': False,
                         'duration': animation['length'] * TICKS, 'audio': False}))
            expected.append((stock_track, items[path], animation['at'], 0, animation['length']))
        cue_job_index = None
        cue_duration_frames = None
        if sound_cue:
            cue_duration_frames = min(round(sound_cue['duration'] * FPS),
                                      plan['duration_frames'] - sound_cue['start_frame'])
            if cue_duration_frames <= 0:
                raise ValueError('Sound cue is too short or starts beyond the FilmCraft sequence.')
            cue_duration = min(round(sound_cue['duration'] * TICKS * FPS),
                               (plan['duration_frames'] - sound_cue['start_frame']) * TICKS)
            cue_job_index = len(jobs)
            jobs.append(('timeline.place', {
                'item': items[sound_cue['path']], 'track': 'A4' if studio else 'A2',
                'frame': sound_cue['start_frame'], 'insert': False,
                'sourceIn': 0, 'duration': cue_duration, 'video': False, 'audio': True,
            }))
        results = commands([*cli, '--project', str(temp), '--save'], jobs)
        motion = []
        effects = {m['at']: m['effects'] for m in plan.get('picture_moves', [])}
        for index, source, layer in visual:
            dw, dh = display_size(source)
            slot = int(height * 0.51) // 2 * 2 if layer and layer != 'stock' else height
            clip = results[index]['clips'][0]
            scale = 100 * (max if layer == 'stock' else min)(width / dw, slot / dh)
            position = [width / 2, slot / 2]
            if evidence and layer != 'stock':
                scale *= 1.48
                position = [width / 2, round(height * .56)]
            for param, value in [('scale', scale), ('position', position)]:
                motion.append(('effects.setParam', {'clip': clip, 'effect': 'motion',
                                                    'param': param, 'value': value}))
            placement = jobs[index][1]
            fx = effects.get(placement['frame'], ()) if layer is None else ()
            last = placement['duration'] // TICKS - 1
            keys = []
            if 'push' in fx:
                keys.extend([('motion', 'scale', 0, scale), ('motion', 'scale', last, scale * 1.06)])
            if 'fade_in' in fx:
                keys.extend([('opacity', 'opacity', 0, 0), ('opacity', 'opacity', 6, 100)])
            if 'fade_out' in fx:
                keys.extend([('opacity', 'opacity', last-6, 100), ('opacity', 'opacity', last, 0)])
            for effect, param, frame, value in keys:
                motion.append(('effects.setParam', {'clip': clip, 'effect': effect, 'param': param,
                               'value': value, 'time': (placement['frame'] + frame) * TICKS,
                               'keyframe': True}))
        for entry in plan['timeline'][1:]:
            motion.append(('markers.add', {'target': 'program', 'time': entry['at'] * TICKS,
                                           'name': entry['purpose'].capitalize()[:90],
                                           'comment': 'Cut or cue from the validated edit plan.'}))
        if cue_job_index is not None:
            cue_clip = results[cue_job_index]['clips'][0]
            motion.append(('effects.setParam', {'clip': cue_clip, 'effect': 'volume',
                                                'param': 'level', 'value': sound_cue['gain_db']}))
        if plan['captions']:
            motion += [
                ('captions.import', {'path': str(directory / 'captions.srt'), 'name': 'Narration'}),
                ('captions.setStyle', {'track': 'C1', 'font': 'Lato' if evidence else 'DejaVu Sans',
                                       'size': 25 if evidence else 34, 'color': '#ffffff',
                                       'background': evidence or not studio, 'backgroundColor': '#101F2AEF',
                                       'outline': 0 if evidence else 3 if studio else 0, 'outlineColor': '#142C3A',
                                       'margin': 0.10 if evidence else 0.065, 'align': 'center', 'anchor': 'bottom'}),
            ]
        commands([*cli, '--project', str(temp), '--save-as', str(project)], motion)
        reopened = [*cli, '--project', str(project)]
        sequence = json.loads(run([*reopened, 'inspect', 'sequence']))
        actual = [(number, item['item'], item['startFrame'], item['sourceIn'] // TICKS, item['durationFrames'])
                  for number, track in enumerate(sequence['video']) for item in track['items']]
        if (sorted(actual) != sorted(expected) or sequence['durationFrames'] != plan['duration_frames']
                or (sequence['settings']['width'], sequence['settings']['height']) != (width, height)):
            raise ValueError('Reopened FilmCraft timeline did not match the validated frame positions.')
        for at, fx in effects.items():
            item = next(c for c in sequence['video'][0]['items'] if c['startFrame'] == at)
            for effect, param, count in [('motion', 'scale', 2 * ('push' in fx)),
                                         ('opacity', 'opacity', 2 * sum(f.startswith('fade') for f in fx))]:
                if count and not any(e['effect'] == effect and e['params'][param]['keyframes'] == count
                                     for e in item['effects']):
                    raise ValueError('Reopened FilmCraft project lost picture keyframes.')
        expected_audio = [(0, plan['duration_frames'])] if (plates or studio) else [
            (e['at'], e['source_out'] - e['source_in']) for e in plan['timeline']
            if e['track'] == 'V1' and sources[e['source_id']]['audio']]
        if [(c['startFrame'], c['durationFrames']) for c in sequence['audio'][0]['items']] != expected_audio:
            raise ValueError('Reopened FilmCraft timeline did not match audio coverage.')
        if studio and any([(c['startFrame'], c['durationFrames']) for c in track['items']] != expected_audio
                          for track in sequence['audio'][1:3]):
            raise ValueError('Reopened FilmCraft timeline did not match the music and accents.')
        if sound_cue:
            cue_track_index = 3 if studio else 1
            cue_items = sequence['audio'][cue_track_index]['items']
            volume = (next((effect for effect in cue_items[0]['effects']
                            if effect['effect'] == 'volume'), None) if len(cue_items) == 1 else None)
            level = volume['params']['level']['value'] if volume else None
            gain = float(level[6:-1]) if isinstance(level, str) and level.startswith('Float(') else None
            if (len(cue_items) != 1
                    or (cue_items[0]['startFrame'], cue_items[0]['durationFrames'])
                    != (sound_cue['start_frame'], cue_duration_frames)
                    or gain is None or abs(gain - sound_cue['gain_db']) > 0.01):
                raise ValueError('Reopened FilmCraft timeline did not retain sound cue timing and volume.')
        if plan['captions']:
            track = json.loads(run([*reopened, 'exec', 'captions.list', 'track=C1']))
            cues = track['tracks'][0]['captions']
            actual_cues = [(cue['start'], cue['end'], cue['text']) for cue in cues]
            expected_cues = [(cue['start'] * TICKS, cue['end'] * TICKS, cue['text'])
                             for cue in plan['captions']]
            if actual_cues != expected_cues:
                raise ValueError('Reopened FilmCraft caption track did not match cue count.')
        return 'FilmCraft 0.6.0 native project reopened with matching frame positions, duration, and audio coverage.'
    except (ValueError, OSError, KeyError, TypeError, IndexError):
        project.unlink(missing_ok=True)
        raise
    finally:
        temp.unlink(missing_ok=True)
