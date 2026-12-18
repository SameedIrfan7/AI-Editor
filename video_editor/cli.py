"""One-command local video editor."""

import argparse
import json
import math
from pathlib import Path
import shutil
import sqlite3
from subprocess import TimeoutExpired
from tempfile import TemporaryDirectory

from . import corrections, filmcraft, render, routing, studio
from .capabilities import available_capabilities, load_registry
from .media import Analyzer, IMAGES, MEDIA, default_model, digest, inspect, write_json
from .motion import NAMES
from .plan import FPS, THEME, build, validate

ROOT = Path(__file__).resolve().parent.parent
BUNDLED_SD = ROOT / '.cache' / 'runtime' / 'sd-f036d77' / 'sd-cli'


def arguments():
    parser = argparse.ArgumentParser(prog='vlog')
    parser.add_argument('--cache', type=Path, default=ROOT / '.cache' / 'vlog')
    commands = parser.add_subparsers(dest='command', required=True)
    from .director import register
    register(commands)
    trends=commands.add_parser('trends',help='Research public India creator topics and music with the ten local desks')
    trends.add_argument('--refresh',action='store_true',help='Check feeds even if today’s report exists')
    motion = commands.add_parser('remotion', help='Render the local React project with Remotion')
    motion.add_argument('action', choices=['list', 'proof', 'render'])
    motion.add_argument('--composition', default='D4vnci')
    motion.add_argument('--out', type=Path, help='New PNG folder for proof or new MP4 for render')
    motion.add_argument('--frames', help='Comma-separated frame numbers for proof')
    search = commands.add_parser('search', help='Search saved local scene observations by meaning')
    search.add_argument('--plan', type=Path, required=True)
    search.add_argument('--query', required=True)
    edit = commands.add_parser('edit', help='Analyze local media, plan, and produce a private draft')
    edit.add_argument('--media', type=Path)
    edit.add_argument('--local-broll', action='store_true', help='Match narration to unused local video')
    edit.add_argument('--brief', default='')
    edit.add_argument('--out', type=Path, required=True)
    edit.add_argument('--reference', type=Path, action='append', default=[])
    edit.add_argument('--reference-link', action='append', default=[])
    edit.add_argument('--avatar', type=Path)
    edit.add_argument('--duration', type=float, help='Maximum target seconds for an ordinary edit')
    edit.add_argument('--aspect')
    edit.add_argument('--theme', choices=[THEME])
    edit.add_argument('--whisper-model', type=Path, default=default_model())
    edit.add_argument('--no-transcription', action='store_true')
    planner_mode = edit.add_mutually_exclusive_group()
    planner_mode.add_argument('--text-only-planner', action='store_true',
                              help='Use local Qwen2.5 planning without visual Qwen3-VL inspection')
    planner_mode.add_argument('--offline-heuristic', action='store_true',
                              help='Explicitly bypass local Qwen models and use the deterministic planner')
    edit.add_argument('--beat-sync', action='store_true', help='Align eligible cuts to local music hits')
    edit.add_argument('--smart-motion', action='store_true', help='Gentle push-ins and dips on silent montages')
    edit.add_argument('--auto-correct', action='store_true', help='Check and remove defective local cutaways')
    edit.add_argument('--ai-review', action='store_true', help='Inspect rendered boundary frames locally')
    edit.add_argument('--music', type=Path, help='Local music bed, ducked under program audio')
    edit.add_argument('--dry-run', action='store_true')
    edit.add_argument('--project', help='Retrieve corrections recorded for this project name')
    edit.add_argument('--no-editor', action='store_true')
    replay = commands.add_parser('render', help='Validate and render a local edit-plan.json')
    replay.add_argument('--plan', type=Path, required=True)
    replay.add_argument('--out', type=Path, required=True)
    replay.add_argument('--no-editor', action='store_true')
    replay.add_argument('--auto-correct', action='store_true', help='Check and remove black local cutaways')
    replay.add_argument('--music', type=Path, help='Local music bed, ducked under program audio')
    replay.add_argument('--sound-cue', type=Path, help='Mix a local audio cue into the rendered output')
    replay.add_argument('--sound-cue-frame', type=int, help='Cue start frame; defaults to 0')
    replay.add_argument('--sound-cue-gain-db', type=float, help='Cue gain in dB; defaults to -18')
    replay.add_argument('--progress-file', type=Path, help=argparse.SUPPRESS)
    review = commands.add_parser('review', help='Open a loopback-only local edit and stock-media review UI')
    review.add_argument('--plan', type=Path, required=True)
    review.add_argument('--out', type=Path, required=True)
    review.add_argument('--host', default='127.0.0.1')
    review.add_argument('--port', type=int, default=8765)
    edit.add_argument('--studio', action='store_true', help='Replace the presenter background and add an original audio bed')
    for command in (edit, replay):
        command.add_argument('--motion', choices=NAMES, help='Add a motion preset to this render')
        command.add_argument('--motion-at', type=int, help='Motion start frame (default 0)')
        command.add_argument('--motion-length', type=int, help='Motion duration in frames (default 60)')
        command.add_argument('--motion-text', help='Title or wordmark for the selected motion preset')
        command.add_argument('--matting-model', type=Path, default=ROOT / '.cache' / 'models' / studio.MODEL)
        command.add_argument('--office-image', type=Path, help='Use a supplied local still behind the presenter')
        command.add_argument('--image-model', type=Path, help='Use an existing local stable-diffusion.cpp checkpoint')
        command.add_argument('--sd-cli', default=str(BUNDLED_SD) if BUNDLED_SD.is_file() else 'sd-cli', help='Path to the local stable-diffusion.cpp executable')
        command.add_argument('--generate', choices=['office', 'cutaways', 'both'], default='both')
        command.add_argument('--fast-images', action='store_true', help='Generate lower-resolution local artwork with fewer steps')
        command.add_argument('--sd-backend', choices=['cpu', 'diffusion=vulkan0,vae=cpu,te=cpu'],
                             help='Use CPU or the tested Vulkan diffusion and CPU decode combination')
    feedback = commands.add_parser('correction', help='Manage scoped local edit feedback')
    actions = feedback.add_subparsers(dest='action', required=True)
    add = actions.add_parser('add')
    add.add_argument('--plan', type=Path, required=True)
    add.add_argument('--updated', type=Path)
    add.add_argument('--cut', type=int)
    scope = add.add_mutually_exclusive_group(required=True)
    scope.add_argument('--project')
    scope.add_argument('--standing', action='store_true')
    for sub in [add, actions.add_parser('edit')]:
        sub.add_argument('--reason', required=True)
        sub.add_argument('--decision', choices=['approved', 'rejected'], required=sub == add)
        if sub != add:
            sub.add_argument('id', type=int)
    actions.add_parser('list')
    actions.add_parser('delete').add_argument('id', type=int)
    return parser


def input_paths(path):
    if path is None:
        return []
    if path.is_dir():
        return [p for p in sorted(path.rglob('*')) if p.is_file() and p.suffix.lower() in MEDIA]
    return [path]


def make_plan(args, cache):
    if args.duration is not None and (not math.isfinite(args.duration) or args.duration < 1 / FPS):
        raise ValueError('Duration must be finite and at least one frame.')
    warnings = []
    registry = load_registry()
    available, unavailable = available_capabilities(registry)
    analyzer = Analyzer(cache, None if args.no_transcription else args.whisper_model)
    media = []
    seen = set()
    avatar = inspect(args.avatar, 'avatar') if args.avatar else None
    for path in input_paths(args.media):
        source = inspect(path, 'raw')
        if source['video'] and source['duration'] >= 1 / FPS:
            if source['id'] not in seen and (not avatar or source['id'] != avatar['id']):
                media.append(source)
                seen.add(source['id'])
        else:
            warnings.append(f'{path.name}: excluded from the picture edit because it has no usable video frames.')
    media.sort(key=lambda s: (s['file_mtime'], s['path']))
    for source in media + ([avatar] if avatar else []):
        source['analysis'] = analyzer.analyze(source)
    refs = []
    for path in args.reference:
        ref = inspect(path, 'reference')
        ref['analysis'] = analyzer.analyze(ref, transcribe=False) if path.suffix.lower() not in IMAGES else {
            'pace': None, 'shots': [], 'warnings': ['Still reference cataloged. Semantic image style extraction unavailable.']}
        refs.append(ref)
    if args.reference_link:
        warnings.append(f'{len(args.reference_link)} public reference link(s) recorded for review. Network access was not requested or used.')
    primary_input = args.media or args.avatar
    project = args.project or (str(primary_input.resolve()) if primary_input else None)
    notes = corrections.relevant(cache / 'corrections.sqlite3', project, args.brief)
    theme, studio_enabled = routing.choose_finish(args.brief, media, avatar, args.theme, args.studio,
                                                   bool(args.office_image or args.image_model))
    plan = build(media, avatar, args.brief, args.duration, args.aspect, theme, refs, notes)
    from .rhythm import reference_style
    style = reference_style(refs)
    if style:
        plan['reference_style'] = style
        warnings.append(f"Reference analysis measured {style['shots']} shots, median length "
                        f"{style['median_seconds']}s, median motion {style['median_motion']}.")
    if not args.offline_heuristic:
        from .model_planning import plan_locally

        def model_progress(message):
            print(f'{message}...', flush=True)

        plan = plan_locally(
            media, plan, args.brief, text_only=args.text_only_planner,
            capabilities=available, unavailable_capabilities=unavailable,
            progress=model_progress, corrections=notes,
        )
    else:
        renderer = next((entry['id'] for entry in available if entry['kind'] == 'renderer'), None)
        if renderer is None:
            raise ValueError('The capability registry has no available local renderer.')
        plan['renderer_id'] = renderer
        plan['skill_selections'] = []
        plan['preflight'] = {
            'status': 'model-bypass-explicit',
            'renderer_id': renderer,
            'caption_choice': 'existing' if plan['captions'] else 'not-model-selected',
            'sound_choice': 'preserve_source_audio',
            'skill_selections': [],
            'unsupported_requests': [],
            'models_used': [],
        }
    if args.ai_review and (args.offline_heuristic or args.text_only_planner or args.dry_run):
        warnings.append('AI preview review skipped. It requires a rendered edit with vision enabled.')
    if args.local_broll:
        if theme or args.offline_heuristic or args.text_only_planner or args.no_transcription:
            warnings.append('Local B-roll skipped. It requires ordinary edits with vision and transcription.')
        else:
            from .cutaways import add_cutaways
            from .model_planning import OllamaClient
            print('Reviewing local cutaways...', flush=True)
            warnings.extend(add_cutaways(plan, OllamaClient()))
    if studio_enabled:
        plan['finish'] = 'studio'
    plan['editing_workflows'] = routing.selected(
        plan, {entry['id'] for entry in available if entry['kind'] == 'skill'}
    )
    if theme != args.theme or studio_enabled != args.studio:
        warnings.append('The brief or supplied image option selected the tech studio finish.')
    plan['reference_links'] = args.reference_link
    plan['correction_ids'] = [note['id'] for note in notes]
    plan['capabilities'] = {
        'transcription': analyzer.status,
        'visual': ('Qwen3-VL inspected sampled local frames.' if not args.offline_heuristic
                   and not args.text_only_planner else
                   'Visual model inspection was explicitly skipped.' if args.text_only_planner else
                   'Offline heuristic mode: motion and scene changes only.'),
        'planner': ('Qwen2.5 made the cut decisions locally.' if not args.offline_heuristic else
                    'Deterministic offline planner explicitly selected; local Qwen models were bypassed.'),
        'preflight': plan['preflight']['status'],
        'available': [entry['id'] for entry in available],
        'unavailable': unavailable,
    }
    if plan['preflight']['unsupported_requests']:
        warnings.extend('Unsupported request: ' + item
                        for item in plan['preflight']['unsupported_requests'])
    if unavailable:
        warnings.append('Some registered video capabilities are unavailable; see the preflight report.')
    if args.duration and theme:
        warnings.append('Theme duration follows the original narration.')
    for item in media + ([avatar] if avatar else []) + refs:
        for flag in item['analysis']['warnings']:
            warnings.append(f'{Path(item["path"]).name}: {flag}')
        if item['video'] and item['video']['color_transfer'] in ('smpte2084', 'arib-std-b67'):
            warnings.append(f'{Path(item["path"]).name}: HDR source. Preview color has not been verified against the original.')
    if theme == THEME:
        available = {e['operation'] for e in plan['timeline']}
        if not {'chip_heat', 'thermal_throttling'} <= available:
            warnings.append('One or more thermal graphics cues lacked a verified phrase and enough screen time. Check the narration and transcript.')
        if not plan['captions']:
            warnings.append('No timed narration captions were available.')
    if plan.get('sound_cue_suggestions'):
        warnings.append(
            'Qwen planned sound-cue suggestions, but no cue was rendered automatically. '
            'The replay renderer currently accepts one supplied local audio file with --sound-cue.'
        )
    return plan, warnings


def replay_plan(args):
    plan = json.loads(args.plan.read_text())
    if not isinstance(plan, dict) or not isinstance(plan.get('sources'), list):
        raise ValueError('The supplied file is not an edit plan with a source catalog.')
    sources = []
    for entry in plan['sources']:
        if (not isinstance(entry, dict) or not isinstance(entry.get('path'), str)
                or entry.get('role') not in ('raw', 'avatar', 'stock')):
            raise ValueError('Malformed source record.')
        sources.append(inspect(Path(entry['path']), entry['role']))
    validate(plan, sources)
    return plan, ['Re-rendered from a user-supplied plan.']


def timestamp(frames):
    return render.clock(frames)


def write_report(plan, output, warnings, status, editor, diagnostics):
    sources = {s['id']: s for s in plan['sources']}
    lines = ['# Private draft review', '', status, editor, '',
             f'Canvas {plan["width"]}×{plan["height"]} at {FPS} fps. Planned duration {timestamp(plan["duration_frames"])}.',
             '', '## Timeline', '', '| Track | Destination time | Source | Source in | Source out | Purpose |',
             '| --- | --- | --- | --- | --- | --- |']
    for entry in plan['timeline']:
        source = sources[entry['source_id']]
        name = Path(source['path']).name.replace('|', '∣').replace('\n', ' ')
        purpose = entry['purpose'].replace('|', '∣').replace('\n', ' ')
        lines.append(f'| {entry["track"]} | {timestamp(entry["at"])} | {name} | '
                     f'{timestamp(entry["source_in"])} | {timestamp(entry["source_out"])} | {purpose} |')
    analysis = plan.get('editorial_analysis')
    if isinstance(analysis, dict) and analysis.get('proposed_story'):
        lines.extend(['', '## Proposed story', '',
                      'The timeline above shows the final cuts. These were the initial suggestions.', ''])
        for beat in analysis['proposed_story']:
            lines.append(f"- {beat['role']} — {beat['candidate_id']} "
                         f"({beat['source_id']}, {timestamp(beat['source_in'])}–{timestamp(beat['source_out'])})")
    used = {e['source_id'] for e in plan['timeline']}
    unused = [Path(source['path']).name for sid, source in sources.items() if sid not in used]
    lines += ['', '## Coverage and review', '',
              'Unused sources: ' + (', '.join(unused) if unused else 'none.'),
              'Missing moments or brief coverage require visual review of the supplied footage.',
              'Source file timestamps are treated as ordering hints.',
              'Review narration, caption accuracy, action completion, and continuity at the extracted boundaries.']
    if plan.get('editing_workflows'):
        lines.append('Editing workflows: ' + ', '.join(plan['editing_workflows']) + '.')
    preflight = plan.get('preflight')
    if preflight:
        lines += ['', '## Video preflight', '',
                  f'- Status: {preflight["status"]}.',
                  f'- Renderer: {preflight["renderer_id"]}.',
                  '- Models used: ' + (', '.join(preflight['models_used']) or 'none; model planning was bypassed.'),
                  f'- Caption choice: {preflight["caption_choice"]}.',
                  f'- Sound choice: {preflight["sound_choice"]}.',
                  '- Skill selections are advisory; the app did not execute skill commands.']
        if preflight['skill_selections']:
            lines.extend(
                f'- Skill selected: {item["skill_id"]} — {item["reason"]}'
                for item in preflight['skill_selections']
            )
        else:
            lines.append('- Model-selected skills: none.')
        if preflight['unsupported_requests']:
            lines.extend('- Unsupported: ' + item for item in preflight['unsupported_requests'])
        else:
            lines.append('- Unsupported requests: none reported.')
        unavailable = plan.get('capabilities', {}).get('unavailable', [])
        if unavailable:
            lines.extend(
                f'- Unavailable capability: {item["id"]} — {item["reason"]}'
                for item in unavailable
            )
    if plan.get('motion_effects'):
        lines += ['', '## Motion clips', '']
        for effect in plan['motion_effects']:
            lines.append(f"- {timestamp(effect['at'])} · {effect['name']} · {effect['length']} frames")
    if plan.get('audio_asset'):
        asset = plan['audio_asset']
        lines.extend(['', '## Additional audio', '',
                      f"- {asset['kind']} at frame {asset['frame']}, gain {asset['gain_db']:g} dB."])
    if plan.get('stock_credits'):
        lines += ['', '## Stock sources', '']
        for credit in plan['stock_credits']:
            start = timestamp(credit['at'])
            end = timestamp(credit['at'] + credit['duration_frames'])
            lines.append(
                f'- {credit["creator"]} — [{credit["page_url"]}]({credit["page_url"]}); '
                f'[creator]({credit["creator_url"]}); [license]({credit["license_url"]}); '
                f'used {start}–{end}. Search phrase: “{credit["query"]}”.'
            )
    capability_notes = [
        value for value in plan.get('capabilities', {}).values()
        if isinstance(value, str)
    ]
    for flag in [*capability_notes, *warnings, *diagnostics]:
        lines.append(f'- {flag}')
    (output / 'review.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')


def studio_assets(plan, args, directory, cache):
    if plan.get('finish') != 'studio':
        if args.office_image or args.image_model:
            raise ValueError('Image options require the studio finish.')
        return {}, {}
    source = next(s for s in plan['sources'] if s['id'] == plan['timeline'][0]['source_id'])
    folder = directory / 'studio'
    folder.mkdir()
    asset_model = args.matting_model.resolve(strict=True)
    office = args.office_image.resolve(strict=True) if args.office_image else None
    generated = {}
    if args.image_model:
        if args.generate in ('office', 'both') and office:
            raise ValueError('Choose a supplied office image or generate an office image.')
        executable = shutil.which(args.sd_cli)
        if not executable:
            raise ValueError('Local image generation requires sd-cli. Supply its path with --sd-cli.')
        model = args.image_model.resolve(strict=True)
        fingerprint = f'{digest(model)}:{digest(Path(executable))}'
        slots = []
        if args.generate in ('office', 'both'):
            slots.append('office')
        if args.generate in ('cutaways', 'both'):
            slots.extend(dict.fromkeys(e['operation'] for e in plan['timeline'] if e['track'] == 'V2'))
        for slot in slots:
            path = folder / f'generated-{slot}.png'
            print(f'Preparing local image for {slot.replace("_", " ")}...', flush=True)
            studio.model_image(slot, path, model, executable, cache / 'generated-images', fingerprint,
                               fast=args.fast_images, backend=args.sd_backend)
            generated[slot] = path
        office = generated.get('office', office)
    background = folder / 'office.png'
    studio.office_plate(background, office, plan['width'], plan['height'])
    matte = studio.matte(source, folder, cache, asset_model, plan['duration_frames'])
    audio = studio.audio_tracks(plan, folder, source)
    return {'office': background, 'matte': matte, **audio}, generated


def execute(args):
    if args.command == 'trends':
        from .creator_agents import run
        return run(args.refresh)
    if args.command == 'studio':
        from .director_ui import launch
        return launch()
    if args.command in ('create','rebuild'):
        from .director import produce
        return produce(args)
    if args.command == 'remotion':
        from .remotion import run_local
        return run_local(args)
    cache = args.cache.resolve()
    cache.mkdir(parents=True, exist_ok=True)
    if args.command == 'search':
        from .model_planning import OllamaClient
        from .search import search
        plan, _ = replay_plan(args)
        print(json.dumps(search(plan, args.query, OllamaClient()), ensure_ascii=False, indent=2))
        return
    if args.command == 'edit' and args.beat_sync and not args.music:
        raise ValueError('--beat-sync requires a local --music file.')
    if args.command == 'correction':
        print(json.dumps(corrections.action(args, cache / 'corrections.sqlite3'), ensure_ascii=False, indent=2))
        return
    if args.command == 'review':
        from .review import serve
        if not 0 <= args.port <= 65535:
            raise ValueError('Port must be between 0 and 65535.')
        serve(args.plan, args.out, cache, args.host, args.port)
        return
    for tool in ('ffmpeg', 'ffprobe'):
        if not shutil.which(tool):
            raise ValueError(f'{tool} is required on PATH.')
    output = args.out.resolve()
    if output.exists() or args.out.is_symlink():
        raise ValueError(f'Output already exists. Pick a new directory: {output}')
    plan, warnings = make_plan(args, cache) if args.command == 'edit' else replay_plan(args)
    validate(plan, plan['sources'])
    sound_cue = None
    sound_cue_frame = None
    sound_cue_gain_db = None
    sound_cue_info = None
    cue_argument = getattr(args, 'sound_cue', None)
    cue_frame_argument = getattr(args, 'sound_cue_frame', None)
    cue_gain_argument = getattr(args, 'sound_cue_gain_db', None)
    saved = plan.get('audio_asset')
    if args.music and cue_argument:
        raise ValueError('Choose either --music or --sound-cue for the additional audio track.')
    music = bool(args.music)
    if music:
        cue_argument = args.music
    if saved and not cue_argument:
        if (not isinstance(saved, dict) or saved.get('kind') not in ('music', 'cue')
                or not isinstance(saved.get('path'), str) or not Path(saved['path']).is_absolute()
                or type(saved.get('frame')) is not int or type(saved.get('gain_db')) not in (int, float)):
            raise ValueError('Invalid saved audio asset.')
        cue_argument = Path(saved['path'])
        music = saved['kind'] == 'music'
        if cue_frame_argument is None:
            cue_frame_argument = saved['frame']
        if cue_gain_argument is None:
            cue_gain_argument = saved['gain_db']
    if cue_argument:
        sound_cue = cue_argument.resolve(strict=True)
        sound_cue_info = inspect(sound_cue, 'rendered')
        if saved and not (args.music or getattr(args, 'sound_cue', None)) and (
                sound_cue_info['sha256'] != saved.get('sha256')):
            raise ValueError('Saved audio file has changed since planning.')
        if not sound_cue_info['audio'] or sound_cue_info['duration'] <= 0:
            raise ValueError('The sound cue must contain a usable audio stream.')
        sound_cue_frame = 0 if cue_frame_argument is None else cue_frame_argument
        sound_cue_gain_db = -18.0 if cue_gain_argument is None else cue_gain_argument
        if not 0 <= sound_cue_frame < plan['duration_frames']:
            raise ValueError('Sound cue frame must fall within the rendered timeline.')
        if not math.isfinite(sound_cue_gain_db) or not -60 <= sound_cue_gain_db <= 12:
            raise ValueError('Sound cue gain must be finite and between -60 and 12 dB.')
        if music and sound_cue_frame:
            raise ValueError('Music beds start at frame zero.')
        plan['audio_asset'] = {'kind': 'music' if music else 'cue', 'path': str(sound_cue),
                               'sha256': sound_cue_info['sha256'], 'frame': sound_cue_frame,
                               'gain_db': sound_cue_gain_db}
    elif cue_frame_argument is not None or cue_gain_argument is not None:
        raise ValueError('--sound-cue-frame and --sound-cue-gain-db require --sound-cue.')
    if args.command == 'edit':
        from .rhythm import moves, music_hits, sync
        if args.beat_sync:
            changes = sync(plan, music_hits(sound_cue, plan['duration_frames']))
            plan['beat_adjustments'] = changes
            warnings.append(f'Music sync moved {len(changes)} eligible cuts within five frames of an accent.')
        if args.smart_motion:
            plan['picture_moves'] = [] if plan['theme'] else moves(plan)
            warnings.append(f"Smart motion affected {len(plan['picture_moves'])} silent clips.")
        validate(plan, plan['sources'])
    if args.motion:
        from .dashboard import revise
        plan, summary = revise(plan, dict(action='motion_add', clip=1, name=args.motion,
                               at=0 if args.motion_at is None else args.motion_at,
                               length=60 if args.motion_length is None else args.motion_length,
                               text=args.motion_text or ''))
        print(summary, flush=True)
    elif any(v is not None for v in (args.motion_at, args.motion_length, args.motion_text)):
        raise ValueError('Specify --motion when setting its timing or text.')
    source_paths = [Path(s['path']) for s in plan['sources']]
    if sound_cue:
        source_paths.append(sound_cue)
    if any(output == path or output in path.parents for path in source_paths):
        raise ValueError('Output must be separate from source files.')
    dry = getattr(args, 'dry_run', False)
    if dry and args.auto_correct:
        warnings.append('Automatic correction skipped during dry run.')
    progress_path = getattr(args, 'progress_file', None)

    def report_progress(phase, progress):
        if progress_path:
            write_json(progress_path, {'phase': phase, 'progress': progress})

    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent, prefix='.vlog-') as staging:
        directory = Path(staging)
        write_json(directory / 'edit-plan.json', plan)
        render.subtitles(plan, directory)
        plates = {}
        studio_files = {}
        cue_asset = None
        diagnostics = []
        if not dry:
            report_progress('Preparing local render', 10)
            studio_files, generated = studio_assets(plan, args, directory, cache)
            plates = render.graphics(plan, directory, generated)
            if sound_cue and not music:
                cue_asset = directory / f'sound-cue{sound_cue.suffix.lower()}'
                shutil.copyfile(sound_cue, cue_asset)
            render.render(plan, directory, plates, studio_files, cue_asset,
                          sound_cue_frame, sound_cue_gain_db, report_progress)
            if music:
                report_progress('Ducking local music under program audio', 80)
                cue_asset = directory / 'music-bed.wav'
                render.music_stem(directory / 'preview.mp4', sound_cue, cue_asset, plan['duration_frames'])
                sound_cue_info = inspect(cue_asset, 'rendered')
                render.mix_sound_cue(directory / 'preview.mp4', cue_asset, plan['duration_frames'],
                                     0, sound_cue_gain_db)
            report_progress('Checking rendered frames and audio', 85)
            diagnostics = render.review(plan, directory)
            if args.auto_correct:
                report_progress('Checking local cutaways for blackouts', 88)
                diagnostics, note = render.correct_black_cutaways(plan, directory, diagnostics)
                warnings.append(note)
            if (getattr(args, 'ai_review', False) and not args.offline_heuristic
                    and not args.text_only_planner):
                from .model_planning import OllamaClient, review_preview
                report_progress('Inspecting rendered frames with Qwen3-VL', 90)
                findings = review_preview(directory, OllamaClient())
                write_json(directory / 'visual-review.json', findings)
                diagnostics.append(f'Qwen3-VL inspected {len(findings)} rendered frames.')
                for observation in findings:
                    for problem in observation['obvious_problems']:
                        when = timestamp(round(observation['timestamp'] * FPS))
                        diagnostics.append(f"Needs review at {when} — {' '.join(problem.split())}")
            if cue_asset:
                label = 'Ducked local music' if music else 'Local sound cue'
                diagnostics.append(f'{label} mixed at frame {sound_cue_frame}, gain {sound_cue_gain_db:g} dB.')
            if studio_files:
                warnings.append('RVM foreground matting ran locally. Instrumental music and rising/falling cues are original synthesized stems.')
                if generated:
                    warnings.append('Image generation ran for ' + ', '.join(generated) + '.')
                elif args.office_image:
                    warnings.append('Studio used the supplied office still and built-in vector diagrams.')
                else:
                    warnings.append('Studio used the built-in office illustration and vector diagrams.')
        output.mkdir()
        for file in directory.iterdir():
            file.rename(output / file.name)
        final_plates = {key: output / path.relative_to(directory) for key, path in plates.items()}
        final_studio = {key: output / path.relative_to(directory) for key, path in studio_files.items()}
        final_cue = output / cue_asset.relative_to(directory) if cue_asset else None
    if dry:
        status = 'Dry run complete. The edit plan passed validation.'
        editor = 'Editor export skipped during dry run.'
    else:
        status = 'Preview rendered and decoded. Frame count, dimensions and audio stream passed automated checks.'
        executable = filmcraft.locate() if not args.no_editor else None
        editor = 'FilmCraft adapter disabled.' if args.no_editor else 'Verified FilmCraft 0.6.0 CLI unavailable. Edit plan retained.'
        if executable:
            try:
                cue_export = ({
                    'path': str(final_cue),
                    'duration': sound_cue_info['duration'],
                    'start_frame': sound_cue_frame,
                    'gain_db': sound_cue_gain_db,
                } if final_cue else None)
                editor = filmcraft.export(plan, output, final_plates, cache / 'filmcraft',
                                          executable, final_studio, cue_export)
            except (ValueError, OSError, KeyError, TypeError, IndexError) as error:
                editor = f'FilmCraft export could not be verified. Edit plan retained. Details: {error}'
    write_report(plan, output, warnings, status, editor, diagnostics)
    report_progress('Reviewing the native project and final output', 95)
    print(status)
    print(editor)
    print(output)
    report_progress('Complete', 100)


def main():
    parser = arguments()
    args = parser.parse_args()
    try:
        execute(args)
    except (ValueError, OSError, RuntimeError, sqlite3.Error, TimeoutExpired) as error:
        parser.exit(1, f'vlog: {error}\n')


if __name__ == '__main__':
    main()
