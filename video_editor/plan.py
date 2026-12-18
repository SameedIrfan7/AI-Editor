"""Build and validate a frame-addressed edit plan."""

from fractions import Fraction
from math import ceil, floor, isfinite
from pathlib import Path
import re
from urllib.parse import urlsplit

from .media import display_size
from .stock import generic_query

FPS = 30
STORY_ROLES = ['hook', 'context', 'action', 'explanation', 'result', 'reflection']
THEME = 'white-office-tech'
GRAPHICS = {'chip_heat', 'thermal_throttling'}


def frame_count(seconds):
    # ffprobe prints seconds to six decimals. Restore whole frame boundaries.
    return floor((seconds + 0.0000005) * FPS)


def canvas(source, aspect, themed):
    width, height = display_size(source)
    if aspect:
        match = re.fullmatch(r'([1-9]\d{0,3}):([1-9]\d{0,3})', aspect)
        if not match:
            raise ValueError('Aspect must be WIDTH:HEIGHT, such as 9:16.')
        ratio = Fraction(*map(int, match.groups()))
        if not Fraction(1, 4) <= ratio <= 4:
            raise ValueError('Aspect must be between 1:4 and 4:1.')
    elif themed:
        return 1080, 1920
    else:
        ratio = Fraction(width, height)
    maximum = 1920 if themed else min(1920, max(width, height))
    return (max(2, int(maximum * min(1, ratio)) // 2 * 2),
            max(2, int(maximum * min(1, 1 / ratio)) // 2 * 2))


def words_between(source, start, end):
    return [word for word in source['analysis']['words']
            if start <= word['start'] and word['end'] <= end + 0.001]


def speech_safe_shots(source):
    """Join adjacent camera shots when the cut would interrupt a spoken phrase."""
    analysis = source['analysis']
    shots = analysis['shots'] or [{'start': 0, 'end': source['duration'], 'motion': 0}]
    words = analysis['words']
    pending = dict(shots[0])
    index = 0
    for shot in shots[1:]:
        boundary = shot['start']
        while index < len(words) and words[index]['end'] <= boundary:
            index += 1
        interrupted = index < len(words) and words[index]['start'] < boundary
        if 0 < index < len(words):
            previous, following = words[index - 1], words[index]
            interrupted |= (following['start'] - previous['end'] <= 0.28
                            and not previous['text'].endswith(('.', '?', '!')))
        if interrupted:
            pending['end'] = shot['end']
            pending['motion'] = max(pending['motion'], shot['motion'])
        else:
            yield pending
            pending = dict(shot)
    yield pending


def candidates(sources, brief):
    terms = set(re.findall(r'\b[a-z]{4,}\b', brief.lower()))
    result = []
    for source in sources:
        for shot in speech_safe_shots(source):
            # Find phrase or silence boundaries for long scenes, preserving a global source catalog.
            start, end = shot['start'], shot['end']
            words = words_between(source, start, end)
            breaks = [
                (previous['end'] + word['start']) / 2 for previous, word in zip(words, words[1:])
                if word['start'] >= previous['end'] and (word['start'] - previous['end'] > 0.28
                    or previous['text'].endswith(('.', '?', '!')))
            ]
            breaks.extend(s for s in source['analysis']['silences']
                          if start < s < end and not any(w['start'] < s < w['end'] for w in words))
            while start < end:
                target = min(start + 8, end)
                if target < end:
                    nearby = [b for b in breaks if start + 3 <= b <= start + 15]
                    if nearby:
                        target = min(nearby, key=lambda b: abs(b - target))
                    elif end - start <= 11 and words:
                        target = end
                    elif words:
                        phrase_ends = [w['end'] for w in words if start + 4 <= w['end'] <= start + 11]
                        target = min(phrase_ends, key=lambda b: abs(b - target)) if phrase_ends else target
                if end - target < 0.4:
                    target = end
                first, last = frame_count(start), frame_count(target)
                if last > first:
                    spoken = ' '.join(w['text'] for w in words if start <= w['start'] < target)
                    relevance = len(terms & set(re.findall(r'\b[a-z]{4,}\b', spoken.lower())))
                    result.append({'source': source, 'in': first, 'out': last, 'motion': shot['motion'],
                                   'score': relevance * 6 + min(shot['motion'], 20) / 4 + bool(spoken),
                                   'transcript': spoken[:500]})
                start = target
    return result


def choose(raw, avatar, brief, seconds, references, corrections):
    lower = brief.lower()
    short = bool(re.search(r'\b(short|reel|quick|montage)\b', lower))
    if len(raw) == 1 and raw[0]['duration'] <= (seconds or (35 if short else float('inf'))):
        source = raw[0]
        return [(source, 0, frame_count(source['duration']), 'Single continuous source')]
    target = frame_count(seconds or (35 if short else 75))
    measured = [r['analysis']['pace'] for r in references if r['analysis']['pace']]
    if measured and not seconds:
        target = min(target, frame_count(max(8, sum(measured) / len(measured) * 12)))
    catalog = candidates(raw, brief)
    for item in catalog:
        for correction in corrections:
            cut = correction['cut']
            if (cut and item['source']['sha256'] == cut['sha256']
                    and item['in'] < cut['source_out'] and item['out'] > cut['source_in']):
                item['score'] += 12 if correction['decision'] == 'approved' else -20
    # Select from the whole catalog, then restore within-source chronology.
    ranked = sorted(range(len(catalog)), key=lambda i: catalog[i]['score'], reverse=True)
    chosen = set()
    used = 0
    for i in ranked:
        item = catalog[i]
        length = item['out'] - item['in']
        if length <= target - used:
            chosen.add(i)
            used += length
    if not chosen and catalog:
        for index in ranked:
            item = catalog[index]
            end = item['in'] + target
            words = words_between(item['source'], item['in'] / FPS, item['out'] / FPS)
            safe = [ceil(w['end'] * FPS - 1e-6) for w in words if w['end'] * FPS <= end]
            if safe:
                end = max(safe)
            if not any(w['start'] * FPS < end < w['end'] * FPS - 1e-6 for w in words):
                return [(item['source'], item['in'], end, 'Selected excerpt')]
        raise ValueError('No safe cut fits the duration. Allow more time for the first spoken word.')
    picks = []
    for i, item in enumerate(catalog):
        if i in chosen:
            if picks and picks[-1][0]['id'] == item['source']['id'] and picks[-1][2] == item['in']:
                source, start, _, purpose = picks[-1]
                picks[-1] = (source, start, item['out'], purpose)
            else:
                picks.append((item['source'], item['in'], item['out'],
                              'Relevant spoken moment' if item['transcript'] else 'Observed scene or continuity'))
    if avatar and picks and re.search(r'\b(avatar|presenter|host)[ -](intro|opening)\b', lower):
        available = min(frame_count(avatar['duration']), target - used, 6 * FPS)
        endpoints = [frame_count(w['end']) for w in avatar['analysis']['words']
                     if w['text'].endswith(('.', '?', '!')) and frame_count(w['end']) <= available]
        if endpoints and max(endpoints) > 0:
            picks.insert(0, (avatar, 0, max(endpoints), 'Requested presenter introduction'))
    return picks


def caption_groups(source):
    words = source['analysis']['words']
    if not words:
        return []
    # Work backwards to balance legibility, spoken phrasing and screen time.
    penalty = [float('inf')] * len(words) + [0.0]
    boundaries = [0] * len(words)
    weak_end = {'a', 'an', 'the', 'this', 'that', 'to', 'for', 'of', 'and', 'or', 'with', 'they', 'it'}
    clauses = {'when', 'if', 'because', 'to', 'but', 'and', 'why', 'after'}
    for first in range(len(words) - 1, -1, -1):
        for last in range(first + 1, min(first + 12, len(words)) + 1):
            group = words[first:last]
            text = ' '.join(w['text'] for w in group)
            duration = group[-1]['end'] - group[0]['start']
            if len(group) > 1 and (len(text) > 46 or duration > 3.0
                    or group[-1]['start'] - group[-2]['end'] > .55
                    or group[-2]['text'].endswith(('.', '?', '!'))):
                break
            end_word = re.sub(r'[^a-z]', '', group[-1]['text'].lower())
            next_word = words[last]['text'].lower() if last < len(words) else ''
            score = 1.0 + (max(0, .9 - duration) * 6) + (max(0, 17 - len(text)) / 15)
            if end_word in weak_end and not text.endswith(('.', ',', '?', '!')):
                score += 4
            if text.endswith(('.', ',', '?', '!')) or next_word in clauses:
                score -= .8
            if score + penalty[last] < penalty[first]:
                penalty[first] = score + penalty[last]
                boundaries[first] = last
    groups = []
    at = 0
    while at < len(words):
        last = boundaries[at]
        groups.append(words[at:last])
        at = last
    return groups


def captions(source, end_frame):
    entries = []
    for group in caption_groups(source):
        start = max(entries[-1]['end'] if entries else 0, frame_count(group[0]['start']))
        end = min(end_frame, max(start + 1, round(group[-1]['end'] * FPS)))
        if end > start:
            entries.append({'start': start, 'end': end,
                            'text': ' '.join(w['text'] for w in group).replace('\n', ' ')})
    return entries


def thermal_graphics(source, total):
    words = source['analysis']['words']
    tokens = [re.sub(r'[^a-z]', '', w['text'].lower()) for w in words]
    cues = {}
    takeaway = total - FPS
    for index, token in enumerate(tokens):
        window = tokens[index:index + 5]
        if token.startswith('chip') and any(w.startswith(('heat', 'hot', 'warm')) for w in window[1:]):
            cues.setdefault('chip_heat', frame_count(words[index]['start']))
        if token == 'thermal' and window[1:2] == ['throttling']:
            cues.setdefault('thermal_throttling', frame_count(words[index]['start']))
            for after in range(index + 2, len(words)):
                if words[after - 1]['text'].endswith(('.', '?', '!')) and (
                        tokens[after:after + 3] in (['and', 'its', 'why'], ['and', 'thats', 'why'])
                        or tokens[after] in ('so', 'ultimately', 'remember')):
                    takeaway = min(takeaway, frame_count(words[after]['start']))
                    break
    layers = []
    ordered = sorted(cues.items(), key=lambda cue: cue[1])
    for index, (kind, start) in enumerate(ordered):
        next_cue = ordered[index + 1][1] if index + 1 < len(ordered) else total
        # Give the host an opening and a closing beat, even with a tight narration.
        if start < FPS // 2:
            continue
        end = min(start + 4 * FPS, next_cue, takeaway if kind == 'thermal_throttling' else total - FPS)
        if end - start >= 18:
            layers.append({'operation': kind, 'source_id': source['id'], 'source_in': start,
                           'source_out': end, 'at': start, 'track': 'V2', 'purpose': kind.replace('_', ' ')})
    return layers


def build(raw, avatar, brief, seconds, aspect, theme, references, corrections):
    themed = theme == THEME
    if themed:
        source = avatar or (raw[0] if len(raw) == 1 else None)
        if not source or not source['video'] or not source['audio']:
            raise ValueError('Supply the local phone-heating MP4 with --avatar or as the only --media file.')
        picks = [(source, 0, frame_count(source['duration']), 'Original presenter and narration')]
    elif raw:
        picks = choose(raw, avatar, brief, seconds, references, corrections)
    else:
        raise ValueError('Supply at least one video with --media for an ordinary edit.')
    if not picks:
        raise ValueError('No usable selections at the requested duration.')
    width, height = canvas(picks[0][0], aspect, themed)
    timeline = []
    at = 0
    for source, start, end, purpose in picks:
        timeline.append({'source_id': source['id'], 'source_in': start, 'source_out': end,
                         'at': at, 'track': 'V1', 'operation': 'cut', 'purpose': purpose})
        at += end - start
    return {
        'schema_version': 1, 'planner': 'offline-heuristic', 'theme': theme, 'brief': brief,
        'time_base': '1/30', 'width': width, 'height': height, 'duration_frames': at,
        'sources': raw + ([avatar] if avatar else []),
        'references': references,
        'timeline': timeline + (thermal_graphics(source, at) if themed else []),
        'captions': captions(source, at) if themed else [],
        'stock_credits': [],
    }


def validate(plan, sources):
    """Validate against the independently probed allowlist before any rendering."""
    if (type(plan) is not dict or type(plan.get('schema_version')) is not int
            or plan['schema_version'] != 1 or plan.get('time_base') != '1/30'):
        raise ValueError('Unsupported edit-plan schema or timeline time base.')
    for key in ('width', 'height'):
        size = plan.get(key)
        if type(size) is not int or size < 2 or size > 1920 or size % 2:
            raise ValueError(f'Invalid canvas {key}.')
    duration = plan.get('duration_frames')
    if type(duration) is not int or duration <= 0 or plan.get('theme') not in (None, THEME):
        raise ValueError('Invalid duration or theme.')
    if plan.get('finish') is not None and (plan['finish'] != 'studio' or plan.get('theme') != THEME):
        raise ValueError('The studio finish requires the white-office tech theme.')
    treatment = plan.get('treatment')
    if treatment is not None and (treatment != 'thermal-evidence' or plan.get('finish') != 'studio'):
        raise ValueError('Unknown studio edit treatment.')
    graphics = GRAPHICS | ({'phone_hook'} if treatment == 'thermal-evidence' else set())
    catalog = {s['id']: s for s in sources}
    if 'editorial_analysis' in plan:
        analysis = plan['editorial_analysis']
        beats = analysis.get('proposed_story') if isinstance(analysis, dict) else None
        if not isinstance(beats, list) or len(beats) > 6:
            raise ValueError('Invalid proposed story.')
        for beat in beats:
            if (not isinstance(beat, dict) or beat.get('role') not in STORY_ROLES
                    or not isinstance(beat.get('candidate_id'), str)
                    or not re.fullmatch(r'C[0-9]{2}', beat['candidate_id'])
                    or not isinstance(beat.get('source_id'), str) or beat['source_id'] not in catalog
                    or type(beat.get('source_in')) is not int or type(beat.get('source_out')) is not int
                    or not 0 <= beat['source_in'] < beat['source_out'] <= frame_count(
                        catalog[beat['source_id']]['duration'])):
                raise ValueError('Invalid proposed story scene.')
    declared = plan.get('sources')
    if not isinstance(declared, list) or len(declared) != len(catalog):
        raise ValueError('Invalid source catalog.')
    seen = set()
    for item in declared:
        if (not isinstance(item, dict) or not isinstance(item.get('id'), str)
                or item['id'] in seen or item['id'] not in catalog
                or any(item.get(key) != catalog[item['id']][key]
                       for key in ('path', 'sha256', 'video', 'audio', 'duration', 'role'))
                or item.get('role') not in ('raw', 'avatar', 'stock')
                or not Path(item['path']).is_absolute()):
            raise ValueError('Source catalog differs from the probed inputs.')
        seen.add(item['id'])
    if not isinstance(plan.get('timeline'), list):
        raise ValueError('Invalid timeline.')
    positions = {'V1': 0, 'V2': 0, 'V3': 0}
    bases = []
    stock_entries = []
    for entry in plan['timeline']:
        common_keys = {'source_id', 'source_in', 'source_out', 'at', 'track', 'operation', 'purpose'}
        is_stock_entry = isinstance(entry, dict) and entry.get('operation') == 'stock_broll'
        keys = common_keys | ({'placement_id'} if is_stock_entry else set())
        if not isinstance(entry, dict) or set(entry) != keys:
            raise ValueError('Malformed timeline entry.')
        if not all(type(entry[k]) is int for k in ('source_in', 'source_out', 'at')):
            raise ValueError('Cut times must use integer timeline frames.')
        if not all(isinstance(entry[k], str) for k in ('source_id', 'track', 'operation', 'purpose')):
            raise ValueError('Invalid timeline entry type.')
        track, op = entry['track'], entry['operation']
        source = catalog.get(entry['source_id'])
        start, end, at = entry['source_in'], entry['source_out'], entry['at']
        if (not source or not source['video'] or not isfinite(source['duration'])
                or not 0 <= start < end <= frame_count(source['duration'])
                or not 0 <= at < at + end - start <= duration):
            raise ValueError('Timeline entry exceeds its source or destination bounds.')
        if track == 'V1' and op == 'cut' and at == positions['V1']:
            bases.append(entry)
        elif (track == 'V2' and plan['theme'] == THEME and op in graphics and at >= positions['V2']
              and any(b['source_id'] == entry['source_id'] and b['source_in'] <= start < end <= b['source_out']
                      and b['at'] + start - b['source_in'] == at for b in bases)):
            pass
        elif track == 'V3' and op == 'local_broll' and source['role'] == 'raw':
            pass
        elif (track == 'V3' and op == 'stock_broll' and source['role'] == 'stock'
              and isinstance(entry.get('placement_id'), str)
              and re.fullmatch(r'[0-9a-f]{32}', entry['placement_id'])):
            stock_entries.append(entry)
        else:
            raise ValueError('Unsupported operation, track order, gap or overlap.')
        if track in ('V1', 'V2'):
            positions[track] = at + end - start
    if positions['V1'] != duration:
        raise ValueError('Primary video must cover the timeline exactly.')
    from .motion import validate_effects
    validate_effects(plan)
    moves = plan.get('picture_moves', [])
    if not isinstance(moves, list) or len(moves) > len(bases):
        raise ValueError('Invalid picture moves.')
    eligible = {e['at'] for e in bases if not plan['theme'] and not catalog[e['source_id']]['audio']
                and e['source_out'] - e['source_in'] >= 2 * FPS}
    for move in moves:
        if (not isinstance(move, dict) or type(move.get('at')) is not int or move['at'] not in eligible
                or not isinstance(move.get('effects'), list) or not 1 <= len(move['effects']) <= 3
                or any(fx not in ('push', 'fade_in', 'fade_out') for fx in move['effects'])
                or len(set(move['effects'])) != len(move['effects'])):
            raise ValueError('Unsupported or misplaced picture move.')
        eligible.remove(move['at'])
    placements = [entry['placement_id'] for entry in stock_entries]
    if len(placements) != len(set(placements)):
        raise ValueError('Duplicate stock placement identifier.')
    intervals = sorted((entry['at'], entry['at'] + entry['source_out'] - entry['source_in'])
                       for entry in plan['timeline'] if entry['track'] == 'V3')
    if any(start < 0 or end > duration or (index and start < intervals[index - 1][1])
           for index, (start, end) in enumerate(intervals)):
        raise ValueError('B-roll placements must fit the timeline without overlapping.')
    credits = plan.get('stock_credits', [])
    if not isinstance(credits, list) or len(credits) != len(stock_entries):
        raise ValueError('Every stock placement must have matching source and license details.')
    credit_ids = set()
    for credit in credits:
        required = {'placement_id', 'source_id', 'query', 'page_url', 'creator', 'creator_url',
                    'license_url', 'at', 'duration_frames'}
        if not isinstance(credit, dict) or set(credit) != required:
            raise ValueError('Malformed stock attribution record.')
        entry = next((item for item in stock_entries if item['placement_id'] == credit['placement_id']), None)
        if (entry is None or credit['placement_id'] in credit_ids
                or credit['source_id'] != entry['source_id'] or credit['at'] != entry['at']
                or credit['duration_frames'] != entry['source_out'] - entry['source_in']
                or not isinstance(credit['creator'], str) or not credit['creator'].strip()
                or not _official_pexels_url(credit['page_url'], '/video/')
                or not _official_pexels_url(credit['creator_url'], '/@')
                or credit['license_url'] != 'https://www.pexels.com/license/'
                or generic_query(credit['query']) != credit['query']):
            raise ValueError('Stock attribution does not match the timeline or official Pexels details.')
        credit_ids.add(credit['placement_id'])
    stock_sources = {source_id for source_id, source in catalog.items() if source['role'] == 'stock'}
    if stock_sources != {entry['source_id'] for entry in stock_entries}:
        raise ValueError('Stock source catalog contains unused or unplaced assets.')
    suggestions = plan.get('stock_suggestions', [])
    if not isinstance(suggestions, list) or len(suggestions) > 3:
        raise ValueError('Invalid stock suggestion list.')
    suggestion_intervals = []
    for suggestion in suggestions:
        if (not isinstance(suggestion, dict)
                or set(suggestion) != {'query', 'at_frame', 'duration_frames', 'reason'}
                or generic_query(suggestion.get('query')) != suggestion.get('query')
                or type(suggestion.get('at_frame')) is not int
                or type(suggestion.get('duration_frames')) is not int
                or suggestion['duration_frames'] <= 0
                or suggestion['at_frame'] < 0
                or suggestion['at_frame'] + suggestion['duration_frames'] > duration
                or not isinstance(suggestion.get('reason'), str)
                or not 1 <= len(suggestion['reason']) <= 240
                or any(ord(char) < 32 for char in suggestion['reason'])):
            raise ValueError('Invalid or out-of-bounds stock suggestion.')
        suggestion_intervals.append((suggestion['at_frame'],
                                     suggestion['at_frame'] + suggestion['duration_frames']))
    suggestion_intervals.sort()
    if any(start < suggestion_intervals[index - 1][1]
           for index, (start, _) in enumerate(suggestion_intervals) if index):
        raise ValueError('Stock suggestions must not overlap.')
    cue_suggestions = plan.get('sound_cue_suggestions', [])
    if not isinstance(cue_suggestions, list) or len(cue_suggestions) > 5:
        raise ValueError('Invalid sound cue suggestion list.')
    cue_intervals = []
    for cue in cue_suggestions:
        if (not isinstance(cue, dict)
                or set(cue) != {'kind', 'at_frame', 'duration_frames', 'gain_db', 'reason'}
                or cue.get('kind') not in {'chirp', 'click', 'soft-impact', 'low-tone'}
                or type(cue.get('at_frame')) is not int
                or type(cue.get('duration_frames')) is not int
                or cue['duration_frames'] <= 0 or cue['duration_frames'] > 3 * FPS
                or cue['at_frame'] < 0
                or cue['at_frame'] + cue['duration_frames'] > duration
                or type(cue.get('gain_db')) not in (int, float)
                or not isfinite(cue['gain_db']) or not -48 <= cue['gain_db'] <= -6
                or not isinstance(cue.get('reason'), str)
                or not 1 <= len(cue['reason']) <= 240
                or any(ord(char) < 32 for char in cue['reason'])):
            raise ValueError('Invalid or out-of-bounds sound cue suggestion.')
        cue_intervals.append((cue['at_frame'], cue['at_frame'] + cue['duration_frames']))
    cue_intervals.sort()
    if any(start < cue_intervals[index - 1][1]
           for index, (start, _) in enumerate(cue_intervals) if index):
        raise ValueError('Sound cue suggestions must not overlap.')
    if not isinstance(plan.get('captions'), list):
        raise ValueError('Invalid caption list.')
    if plan['theme'] == THEME and (
            len(bases) != 1 or bases[0]['source_in'] != 0
            or not catalog[bases[0]['source_id']]['audio']
            or duration != frame_count(catalog[bases[0]['source_id']]['duration'])):
        raise ValueError('The tech theme requires the original continuous presenter and narration.')
    previous = 0
    for caption in plan['captions']:
        if (not isinstance(caption, dict) or set(caption) != {'start', 'end', 'text'}
                or not all(type(caption[k]) is int for k in ('start', 'end'))
                or not previous <= caption['start'] < caption['end'] <= duration
                or not isinstance(caption['text'], str) or not 1 <= len(caption['text']) <= 90
                or any(ord(c) < 32 for c in caption['text'])):
            raise ValueError('Invalid or overlapping caption.')
        previous = caption['end']


def _official_pexels_url(value, path_prefix):
    try:
        parts = urlsplit(value)
        port = parts.port
    except (TypeError, ValueError):
        return False
    return (parts.scheme == 'https' and parts.hostname == 'www.pexels.com'
            and parts.username is None and parts.password is None
            and port in (None, 443) and parts.path.startswith(path_prefix))
