"""Reversible, typed dashboard edits. All times are 30 fps timeline frames."""

from copy import deepcopy
import json
from pathlib import Path

from .motion import NAMES, TEXT
from .plan import FPS, frame_count, validate

ACTIONS = ('trim_start', 'trim_end', 'split', 'earlier', 'later', 'delete', 'push_in',
           'remove_motion', 'gain_db', 'remove_cutaway')


def snapshot(plan):
    sources = {s['id']: s for s in plan['sources']}
    timeline = []
    for e in plan['timeline']:
        timeline.append(dict(track=e['track'], operation=e['operation'], at=e['at'],
                             length=e['source_out']-e['source_in'], source_in=e['source_in'],
                             name=Path(sources[e['source_id']]['path']).name, purpose=e['purpose']))
    return dict(motion_names=NAMES, motion_text=TEXT, motion_effects=plan.get('motion_effects', []),
                timeline=timeline, captions=plan['captions'], theme=plan.get('theme'),
                audio_gain=plan.get('audio_asset', {}).get('gain_db'),
                sources=[dict(id=s['id'], name=Path(s['path']).name, frames=frame_count(s['duration']))
                         for s in plan['sources'] if s['role'] == 'raw'],
                searchable=any(o.get('source_role') == 'raw' for o in plan.get('model_observations', [])))


def propose(plan, message, selected, client):
    from .model_planning import PLANNING_MODEL, ModelPlanningError
    if not isinstance(message, str) or not message.strip() or len(message) > 800:
        raise ValueError('Describe one change in up to 800 characters.')
    if PLANNING_MODEL not in client.models():
        raise ModelPlanningError('Chat requires local ' + PLANNING_MODEL)
    schema = {'type': 'object', 'additionalProperties': False,
              'properties': {'action': {'type': 'string', 'enum': [*ACTIONS, 'unsupported']},
                             'clip': {'type': 'integer'}, 'value': {'type': 'integer'}},
              'required': ['action', 'clip', 'value']}
    data = snapshot(plan)
    clips = [{'clip': i, 'track': e['track'], 'operation': e['operation'],
              'start_frame': e['at'], 'frames': e['length']} for i, e in enumerate(data['timeline'], 1)]
    reply = client.chat(PLANNING_MODEL, [
        {'role': 'system', 'content': (
            'Translate one requested change to one action. Never generate commands. '
            'Clip numbers start at 1. Use selected clip unless specified. '
            'trim_start and trim_end remove value frames. split uses frames from clip start. '
            'One second is 30 frames. earlier/later move by one slot. gain_db sets absolute '
            'additional audio gain in dB. For other actions set value to 0. '
            'Return unsupported for ambiguous, compound or unavailable actions.')},
        {'role': 'user', 'content': json.dumps(dict(request=message, selected=selected,
           clips=clips, audio_gain=data['audio_gain'], theme=data['theme']), ensure_ascii=False)}
    ], schema)
    if (not isinstance(reply, dict) or set(reply) != {'action', 'clip', 'value'}
            or reply.get('action') not in ACTIONS):
        raise ValueError('Try one change, such as “Trim half a second from the end of clip 1”.')
    return reply


def revise(original, op):
    if not isinstance(op, dict) or not isinstance(op.get('action'), str):
        raise ValueError('Select an edit.')
    plan = deepcopy(original)
    action = op['action']
    index, value = op.get('clip'), op.get('value', 0)
    if type(value) is not int or type(index) is not int:
        raise ValueError('Use whole frames and clip numbers.')
    entries = plan['timeline']
    if action == 'motion_add':
        item = {key: op.get(key) for key in ('name', 'at', 'length', 'text')}
        if type(item['at']) is not int:
            raise ValueError('Choose a motion start frame.')
        clips = plan.setdefault('motion_effects', [])
        clips.append(item)
        clips.sort(key=lambda e: e['at'])
        summary = f"Add {item['name']} at frame {item['at']}"
    elif action == 'motion_remove':
        clips = plan.get('motion_effects', [])
        if not 1 <= index <= len(clips):
            raise ValueError('Select a motion clip.')
        summary = 'Remove ' + clips.pop(index-1)['name']
    elif action == 'gain_db':
        if not plan.get('audio_asset') or not -60 <= value <= 12:
            raise ValueError('A music or cue track is required. Use −60 to +12 dB.')
        plan['audio_asset']['gain_db'] = value
        summary = f'Set additional audio to {value} dB'
    elif action == 'caption':
        text = op.get('text')
        if not 1 <= index <= len(plan['captions']) or not isinstance(text, str) or not text.strip():
            raise ValueError('Choose a caption and enter its text.')
        plan['captions'][index-1]['text'] = text.strip()
        summary = f'Update caption {index}'
    elif action == 'insert':
        source = next((s for s in plan['sources'] if s['id'] == op.get('source_id') and s['role'] == 'raw'), None)
        at = op.get('at')
        if not source or type(at) is not int or value < 0 or at < 0 or at >= plan['duration_frames']:
            raise ValueError('Choose a local video and a valid playhead position.')
        length = min(3*FPS, frame_count(source['duration']), plan['duration_frames']-at)
        start = min(value, frame_count(source['duration'])-length)
        entries.append(dict(track='V3', operation='local_broll', at=at, source_id=source['id'],
                            source_in=start, source_out=start+length, purpose='Local cutaway'))
        summary = f'Insert silent cutaway at frame {at}'
    elif not 1 <= index <= len(entries):
        raise ValueError('Select a clip on the timeline.')
    else:
        clip = entries[index-1]
        summary = f'{action.replace("_", " ").capitalize()} · clip {index}'
        if action == 'remove_cutaway' and clip['operation'] == 'local_broll':
            entries.remove(clip)
        elif clip['track'] != 'V1' or plan.get('theme'):
            raise ValueError('Choose an ordinary primary clip. Themed narration stays continuous.')
        elif action in ('push_in', 'remove_motion'):
            moves = [m for m in plan.get('picture_moves', []) if m['at'] != clip['at']]
            if action == 'push_in':
                moves.append(dict(at=clip['at'], effects=['push']))
            plan['picture_moves'] = moves
        elif action in ('trim_start', 'trim_end', 'split', 'earlier', 'later', 'delete'):
            if plan.get('motion_effects') and action != 'split':
                raise ValueError('Remove motion clips before changing primary clip timing.')
            if any(e['track'] != 'V1' for e in entries):
                raise ValueError('Remove overlapping tracks before changing primary clip timing.')
            length = clip['source_out'] - clip['source_in']
            # Keep a mapping from the revised sequence back to the original timeline.
            ranges = [(e, e['at'], e['at'] + e['source_out']-e['source_in']) for e in entries]
            i = index - 1
            start = clip['at']
            if action in ('trim_start', 'trim_end', 'split'):
                if not 0 < value < length:
                    raise ValueError('The frame count must be inside the selected clip.')
                boundary = clip['source_in'] + (length-value if action == 'trim_end' else value)
                source = next(s for s in plan['sources'] if s['id'] == clip['source_id'])
                if action != 'split' and any(w['start']*FPS < boundary < w['end']*FPS
                                              for w in source.get('analysis', {}).get('words', [])):
                    raise ValueError('That trim cuts through a spoken word. Choose another frame.')
                summary += f' · {value} frames'
                if action == 'trim_start':
                    clip['source_in'] = boundary
                    ranges[i] = (clip, start+value, start+length)
                elif action == 'trim_end':
                    clip['source_out'] = boundary
                    ranges[i] = (clip, start, start+length-value)
                else:
                    right = dict(clip, source_in=boundary)
                    clip['source_out'] = boundary
                    ranges[i:i+1] = [(clip, start, start+value), (right, start+value, start+length)]
            elif action == 'delete':
                if len(ranges) == 1:
                    raise ValueError('Keep at least one primary clip.')
                ranges.pop(i)
            else:
                j = i + (-1 if action == 'earlier' else 1)
                if not 0 <= j < len(ranges):
                    raise ValueError('That clip is already at the edge.')
                ranges[i], ranges[j] = ranges[j], ranges[i]
            retime(plan, ranges)
        else:
            raise ValueError('Unsupported edit for this clip.')
    validate(plan, plan['sources'])
    return plan, summary


def retime(plan, ranges):
    captions, moves, position = [], [], 0
    cue = plan.get('audio_asset')
    anchor = cue['frame'] if cue and cue['kind'] == 'cue' else None
    new_anchor = None
    for entry, first, last in ranges:
        delta = position-first
        if anchor is not None and first <= anchor < last:
            new_anchor = anchor+delta
        for caption in plan['captions']:
            a, b = max(first, caption['start']), min(last, caption['end'])
            if b > a:
                captions.append(dict(caption, start=a+delta, end=b+delta))
        for move in plan.get('picture_moves', []):
            if move['at'] == entry['at'] and last-first >= FPS*2:
                moves.append(dict(move, at=position))
        entry['at'] = position
        position += last-first
    if anchor is not None:
        if new_anchor is None:
            raise ValueError('This edit would remove the sound cue anchor.')
        cue['frame'] = new_anchor
    plan.update(timeline=[entry for entry, _, _ in ranges], duration_frames=position,
                captions=captions, picture_moves=moves, stock_suggestions=[], sound_cue_suggestions=[])
    plan.pop('beat_adjustments', None)
