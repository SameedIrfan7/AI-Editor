"""Render locally from original sources with the same frame grid as the edit plan."""

from pathlib import Path
import re
from tempfile import TemporaryDirectory

from .media import LOCAL, probe, run
from .plan import FPS, THEME


def clock(frame, separator=',', precision=1000):
    units = round(frame * precision / FPS)
    seconds, fraction = divmod(units, precision)
    minutes, seconds = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    return f'{hours:02}:{minutes:02}:{seconds:02}{separator}{fraction:0{len(str(precision))-1}}'


def subtitles(plan, directory):
    if not plan['captions']:
        return
    lines = []
    for index, cue in enumerate(plan['captions'], 1):
        lines.extend([str(index), f'{clock(cue["start"])} --> {clock(cue["end"])}', cue['text'], ''])
    (directory / 'captions.srt').write_text('\n'.join(lines) + '\n', encoding='utf-8')


def artwork(kind, width, height, studio=False, generated=False):
    # The panel begins at 51% of the picture so the presenter stays visible above it.
    if kind == 'chip_heat':
        body = '''
        <text class="label" x="65" y="1120">CHIP TEMPERATURE</text>
        <text class="title" x="65" y="1228">The chip heats up</text>
        <g transform="translate(68 279) scale(.875 .75)">
        <g fill="none" stroke="#F7A458" stroke-width="13" stroke-linecap="round">
          <path d="M412 1480q-28-25 0-52t0-52 M540 1475q-28-25 0-52t0-52 M668 1480q-28-25 0-52t0-52"/>
        </g>
        <rect x="372" y="1500" width="336" height="190" rx="28" fill="#182C3B" stroke="#A8C6D5" stroke-width="8"/>
        <path d="M425 1500v-37 M540 1500v-37 M655 1500v-37 M425 1690v37 M540 1690v37 M655 1690v37
                 M372 1560h-42 M372 1630h-42 M708 1560h42 M708 1630h42" stroke="#A8C6D5" stroke-width="9"/>
        <rect x="466" y="1550" width="148" height="90" rx="14" fill="#F7A458"/>
        </g>
        '''
    else:
        body = '''
        <text class="label" x="65" y="1120">TEMPERATURE PROTECTION</text>
        <text class="title" x="65" y="1228">Thermal throttling</text>
        <g transform="translate(0 262) scale(1 .79)">
        <rect x="65" y="1360" width="390" height="280" rx="30" fill="#322B2C"/>
        <rect x="625" y="1360" width="390" height="280" rx="30" fill="#19323C"/>
        <path d="M482 1495h108m-31-30 31 30-31 30" fill="none" stroke="#A8C6D5" stroke-width="9"/>
        <text class="small" x="260" y="1485" text-anchor="middle">Heat rises</text>
        <text class="small" x="820" y="1485" text-anchor="middle">Chip slows</text>
        <path d="M224 1550h72m-57-14 39-39 17 17" fill="none" stroke="#F7A458" stroke-width="7"/>
        <path d="M784 1526h72m-57 14 39 39 17-17" fill="none" stroke="#A8DDE6" stroke-width="7"/>
        </g>
        '''
    if generated and kind == 'chip_heat':
        body = """
        <text class="label" x="65" y="1120">CHIP TEMPERATURE</text>
        <text class="title" x="65" y="1228">The chip heats up</text>
        """
    if generated and kind == 'thermal_throttling':
        body = """
        <text class="label" x="65" y="1120">TEMPERATURE PROTECTION</text>
        <text class="title" x="65" y="1228">Thermal throttling</text>
        <rect x="550" y="1292" width="465" height="125" rx="24" fill="#322B2C"/>
        <rect x="550" y="1455" width="465" height="125" rx="24" fill="#19323C"/>
        <path d="M782 1423v27m-12-12 12 12 12-12" stroke="#A8C6D5" stroke-width="6" fill="none"/>
        <text class="small" x="782" y="1370" text-anchor="middle">Heat rises</text>
        <text class="small" x="782" y="1533" text-anchor="middle">Chip slows</text>
        """
    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}"
        viewBox="0 0 1080 1920" preserveAspectRatio="none">
        <style>
        text {{font-family:DejaVu Sans,sans-serif;font-weight:700;fill:#F6FAFC}}
        .label {{font-size:33px;letter-spacing:4px;fill:#A8DDE6}}
        .title {{font-size:66px}}
        .small {{font-size:42px}}
        </style>
        <rect y="978" width="1080" height="942" fill="#101F2A"/>
        <rect y="978" width="1080" height="8" fill="#A8DDE6"/>
        {body}
        </svg>'''


    if studio:
        # Preserve the diagram grammar and typography across both cards.
        for dark, light in {
            '#101F2A': '#F2F4F4', '#F6FAFC': '#142C3A', '#A8DDE6': '#176775',
            '#A8C6D5': '#496774', '#F7A458': '#C75224', '#322B2C': '#F5DDD0',
            '#19323C': '#DCEAEC', '#182C3B': '#D5E3E7',
        }.items():
            svg = svg.replace(dark, light)
        card_height = 638 if generated else 720
        svg = svg.replace('y="978" width="1080" height="942"',
                          f'x="33" y="978" width="1014" height="{card_height}" rx="28"')
        svg = svg.replace('y="978" width="1080" height="8"', 'x="66" y="1020" width="94" height="8" rx="4"')
    return svg


def graphics(plan, directory, generated=None):
    plates = {}
    for entry in plan['timeline']:
        if entry['track'] != 'V2' or entry['operation'] in plates:
            continue
        kind = entry['operation']
        folder = directory / 'graphics'
        folder.mkdir(exist_ok=True)
        svg = folder / f'{kind}.svg'
        png = folder / f'{kind}.png'
        has_image = bool(generated and kind in generated)
        svg.write_text(artwork(kind, plan['width'], plan['height'],
                               plan.get('finish') == 'studio', has_image), encoding='utf-8')
        run(['ffmpeg', '-v', 'error', *LOCAL, '-i', str(svg), '-frames:v', '1',
             '-pix_fmt', 'rgba', '-threads', '1', str(png)])
        if has_image:
            from PIL import Image, ImageDraw, ImageOps
            with Image.open(png) as original, Image.open(generated[kind]) as creation:
                canvas = original.convert('RGBA')
                width, height = canvas.size
                rect = (210, 1268, 660, 310) if kind == 'chip_heat' else (65, 1292, 455, 288)
                x, y, w, h = (round(rect[0] * width / 1080), round(rect[1] * height / 1920),
                              round(rect[2] * width / 1080), round(rect[3] * height / 1920))
                tile = ImageOps.fit(creation.convert('RGB'), (w, h), method=Image.Resampling.LANCZOS)
                warm = kind == 'chip_heat'
                dark, light = ('#271C1B', '#A85D3D') if warm else ('#142C3A', '#32788C')
                tile = ImageOps.colorize(ImageOps.grayscale(tile), dark, light)
                draw = ImageDraw.Draw(tile)
                ink = '#FFD4AA' if warm else '#C9F2EE'
                left, right = int(w * .36), int(w * .64)
                top, bottom = int(h * .40), int(h * .78)
                stroke = max(1, w // 100)
                draw.rounded_rectangle((left, top, right, bottom), radius=stroke * 2,
                                       fill=dark, outline=ink, width=stroke)
                for step in (1, 2, 3, 4):
                    px = left + step * (right - left) // 5
                    draw.line((px, top - stroke * 2, px, top), fill=ink, width=stroke)
                    draw.line((px, bottom, px, bottom + stroke * 2), fill=ink, width=stroke)
                draw.rounded_rectangle((left + stroke * 4, top + stroke * 4,
                                        right - stroke * 4, bottom - stroke * 4),
                                       radius=stroke, fill=light, outline=ink, width=max(1, stroke // 2))
                if warm:
                    for fraction in (.40, .50, .60):
                        px = int(w * fraction)
                        draw.line([(px, int(h * .31)), (px - stroke, int(h * .26)),
                                   (px + stroke, int(h * .20)), (px, int(h * .15))],
                                  fill=ink, width=stroke)
                mask = Image.new('L', (w, h))
                ImageDraw.Draw(mask).rounded_rectangle((0, 0, w - 1, h - 1),
                                                       radius=max(1, w // 25), fill=255)
                canvas.paste(tile, (x, y), mask)
                canvas.save(png)
        plates[kind] = png
    return plates


def fit(width, height, background):
    return (f'scale={width}:{height}:force_original_aspect_ratio=decrease:'
            f'force_divisible_by=2:reset_sar=1,pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:color={background}')


def slices(plan):
    layers = [e for e in plan['timeline'] if e['track'] == 'V2']
    for base in (e for e in plan['timeline'] if e['track'] == 'V1'):
        start, end = base['source_in'], base['source_out']
        for layer in layers:
            if layer['source_id'] != base['source_id'] or not base['source_in'] <= layer['source_in'] < end:
                continue
            if start < layer['source_in']:
                yield base['source_id'], start, layer['source_in'], None
            yield base['source_id'], layer['source_in'], layer['source_out'], layer['operation']
            start = layer['source_out']
        if start < end:
            yield base['source_id'], start, end, None


def video_format(length):
    return f'fps={FPS},tpad=stop_mode=clone:stop=2,trim=end_frame={length}'


def segment(source, first, last, plan, output, effects=()):
    width, height = plan['width'], plan['height']
    length = last - first
    args = ['ffmpeg', '-v', 'error', '-nostdin', '-filter_complex_threads', '2',
            '-ss', f'{first / FPS:.9f}', *LOCAL, '-i', source['path']]
    index = source['video']['index']
    video = f'[0:{index}]{video_format(length)},{fit(width, height, "black")}'
    if 'push' in effects:
        video += (f",zoompan=z='1+0.06*on/{length-1}':x='iw/2-iw/zoom/2':"
                  f"y='ih/2-ih/zoom/2':d=1:s={width}x{height}:fps={FPS}")
    if 'fade_in' in effects:
        video += ',fade=t=in:s=0:n=6'
    if 'fade_out' in effects:
        video += f',fade=t=out:s={length-7}:n=6'
    video += ',format=yuv420p[v]'
    if source['audio']:
        audio = (f'[0:{source["audio"]["index"]}]aresample=48000:async=1:first_pts=0,'
                 f'apad,atrim=end_sample={length * 1600}[a]')
    else:
        audio = f'anullsrc=r=48000:cl=stereo,atrim=end_sample={length * 1600}[a]'
    run([*args, '-filter_complex', f'{video};{audio}', '-map', '[v]', '-map', '[a]',
         *ENCODE, '-ac', '2', '-c:a', 'pcm_s16le', '-map_metadata', '-1', '-map_chapters', '-1', str(output)])
    video = next(s for s in probe(output)['streams'] if s['codec_type'] == 'video')
    if int(video['nb_frames']) != length:
        raise ValueError(f'Source did not decode enough frames at {first / FPS:.3f}s: {source["path"]}')


ENCODE = ['-c:v', 'libx264', '-preset', 'veryfast', '-crf', '18', '-threads:v', '4']
FINAL = ['-c:a', 'aac', '-b:a', '192k', '-movflags', '+faststart',
         '-map_metadata', '-1', '-map_chapters', '-1', 'preview.mp4']
SUBTITLES = ("subtitles=captions.srt:force_style='FontName=DejaVu Sans,FontSize=13,"
             "PrimaryColour=&H00FFFFFF,BorderStyle=3,Outline=3,Shadow=0,Alignment=2,MarginV=19'")


def render_theme(plan, directory, plates, source):
    # Decode the presenter once. Changing the composition does not interrupt video or narration.
    width, height = plan['width'], plan['height']
    length = plan['duration_frames']
    layers = [e for e in plan['timeline'] if e['track'] == 'V2']
    background = '0x101F2A'
    args = ['ffmpeg', '-v', 'error', '-nostdin', '-filter_complex_threads', '2',
            *LOCAL, '-i', source['path']]
    picture = f'[0:{source["video"]["index"]}]{video_format(length)}'
    if layers:
        branches = ''.join(f'[branch{i}]' for i in range(len(layers) + 1))
        filters = [f'{picture},split={len(layers) + 1}{branches}',
                   f'[branch0]{fit(width, height, background)}[full0]']
        half = int(height * 0.51) // 2 * 2
        for i, layer in enumerate(layers, 1):
            args += [*LOCAL, '-i', str(plates[layer['operation']])]
            filters.extend([
                f'[branch{i}]{fit(width, half, background)},pad={width}:{height}:0:0:color={background}[host{i}]',
                f'[host{i}][{i}:v]overlay=format=auto,format=yuv420p[panel{i}]',
                f"[full{i-1}][panel{i}]overlay=enable='between(n,{layer['at']},{layer['source_out'] - 1})'[full{i}]",
            ])
        final = f'[full{len(layers)}]'
    else:
        filters = [f'{picture},{fit(width, height, background)}[full0]']
        final = '[full0]'
    filters.append(f'{final}{SUBTITLES + "," if plan["captions"] else ""}format=yuv420p[v]')
    args += ['-filter_complex', ';'.join(filters), '-map', '[v]', '-map',
             f'0:{source["audio"]["index"]}', '-af', f'aresample=48000:async=1:first_pts=0,atrim=end_sample={length * 1600}']
    run([*args, *ENCODE, *FINAL], cwd=directory)


STUDIO_SUBTITLES = ("subtitles=captions.srt:force_style='FontName=DejaVu Sans,FontSize=15,"
                    "PrimaryColour=&H00FFFFFF,Bold=1,BorderStyle=1,Outline=2.6,Shadow=0.7,Alignment=2,MarginV=17'")


def studio_subtitles(evidence):
    subs = STUDIO_SUBTITLES
    if evidence:
        subs = ("subtitles=captions.srt:original_size=1080x1920:force_style="
                "'FontName=Lato,FontSize=8.6,Bold=1,PrimaryColour=&H00FFFFFF,"
                "BorderStyle=3,BackColour=&H33090C0F,Outline=1.1,Shadow=0,Alignment=2,MarginV=28'")
    return subs


def render_studio(plan, directory, plates, source, assets):
    length = plan['duration_frames']
    width, height = plan['width'], plan['height']
    args = ['ffmpeg', '-v', 'error', '-nostdin', '-filter_complex_threads', '2',
            *LOCAL, '-i', source['path'], *LOCAL, '-i', str(assets['matte']),
            '-loop', '1', '-framerate', str(FPS), *LOCAL, '-i', str(assets['office']),
            *LOCAL, '-i', str(assets['music']), *LOCAL, '-i', str(assets['accents'])]
    evidence = plan.get('treatment') == 'thermal-evidence'
    host = (f'[1:v]scale={round(width * 1.48 / 2) * 2}:{round(height * 1.48 / 2) * 2}[host]'
            if evidence else
            f'[1:v]scale={width}:{height}:force_original_aspect_ratio=decrease:force_divisible_by=2[host]')
    y = f'{round(-height * .18)}' if evidence else '(H-h)/2'
    filters = [host,
               f'[2:v][host]overlay=(W-w)/2:{y}:shortest=1:format=auto[studio0]']
    final = '[studio0]'
    for number, layer in enumerate((e for e in plan['timeline'] if e['track'] == 'V2'), 1):
        args += [*LOCAL, '-i', str(plates[layer['operation']])]
        next_label = f'[studio{number}]'
        plate = f'[{number + 4}:v]'
        if evidence:
            filters.append(f"{plate}setpts=PTS-STARTPTS+{layer['at'] / FPS:.9f}/TB[evidence{number}]")
            plate = f'[evidence{number}]'
        filters.append(f"{final}{plate}overlay=enable='between(n,{layer['at']},{layer['source_out'] - 1})':format=auto{next_label}")
        final = next_label
    subs = studio_subtitles(evidence)
    filters.append(f'{final}{subs + "," if plan["captions"] else ""}format=yuv420p[v]')
    voice = source['audio']['index']
    filters += [
        f'[0:{voice}]aresample=48000:async=1:first_pts=0,aformat=channel_layouts=stereo[voice]',
        '[3:a]aformat=channel_layouts=stereo[bed]',
        '[4:a]aformat=channel_layouts=stereo[accents]',
        f'[voice][bed][accents]amix=inputs=3:duration=first:normalize=0,atrim=end_sample={length * 1600}[a]',
    ]
    run([*args, '-filter_complex', ';'.join(filters), '-map', '[v]', '-map', '[a]',
         '-t', f'{length/FPS:.9f}', *ENCODE, *FINAL], cwd=directory)


def music_stem(preview, music, destination, frames):
    """Loop and fade music, ducking under the actual program audio."""
    duration = frames / FPS
    fade = min(0.5, duration / 3)
    filters = (
        '[0:a:0]aresample=48000,aformat=channel_layouts=stereo,apad[key];'
        f'[1:a:0]aresample=48000,aformat=channel_layouts=stereo,atrim=end_sample={frames * 1600},'
        'asetpts=PTS-STARTPTS[bed];'
        '[bed][key]sidechaincompress=threshold=0.025:ratio=6:attack=15:release=350,'
        f'afade=t=in:d={fade:.6f},afade=t=out:st={duration-fade:.6f}:d={fade:.6f}[stem]'
    )
    run(['ffmpeg', '-v', 'error', '-nostdin', *LOCAL, '-i', str(preview),
         '-stream_loop', '-1', *LOCAL, '-i', str(music), '-filter_complex', filters,
         '-map', '[stem]', '-t', f'{duration:.9f}', '-c:a', 'pcm_s24le', str(destination)],
        timeout=max(60, int(duration * 3)))


def mix_sound_cue(preview, sound_cue, duration_frames, start_frame, gain_db):
    if not 0 <= start_frame < duration_frames:
        raise ValueError('Sound cue frame must fall within the rendered timeline.')
    if not isinstance(gain_db, (int, float)) or not float('-inf') < gain_db < float('inf'):
        raise ValueError('Sound cue gain must be finite.')
    total_samples = duration_frames * 48000 // FPS
    delay_samples = start_frame * 48000 // FPS
    audio_filter = (
        f'[0:a:0]aresample=48000:async=1:first_pts=0,'
        f'aformat=sample_fmts=fltp:channel_layouts=stereo,atrim=end_sample={total_samples}[program];'
        f'[1:a:0]aresample=48000:async=1:first_pts=0,'
        f'aformat=sample_fmts=fltp:channel_layouts=stereo,volume={gain_db:.6f}dB,'
        f'adelay={delay_samples}S:all=1,apad,atrim=end_sample={total_samples}[cue];'
        '[program][cue]amix=inputs=2:duration=first:normalize=0:dropout_transition=0,'
        'alimiter=limit=0.98[a]'
    )
    mixed = preview.with_name('preview-cue-mixed.mp4')
    try:
        run([
            'ffmpeg', '-v', 'error', '-nostdin', '-filter_complex_threads', '2',
            *LOCAL, '-i', str(preview), *LOCAL, '-i', str(sound_cue),
            '-filter_complex', audio_filter, '-map', '0:v:0', '-map', '[a]',
            '-c:v', 'copy', '-c:a', 'aac', '-b:a', '192k', '-ar', '48000', '-ac', '2',
            '-movflags', '+faststart', '-map_metadata', '-1', '-map_chapters', '-1',
            str(mixed),
        ])
        audio = next((stream for stream in probe(mixed)['streams'] if stream['codec_type'] == 'audio'), None)
        if not audio:
            raise ValueError('Sound cue mix did not produce an audio stream.')
        mixed.replace(preview)
    finally:
        mixed.unlink(missing_ok=True)


def render_stock_layers(plan, directory):
    entries = [entry for entry in plan['timeline']
               if entry['track'] == 'V3']
    if not entries:
        return
    entries.sort(key=lambda entry: entry['at'])
    sources = {source['id']: source for source in plan['sources']}
    preview = directory / 'preview.mp4'
    rendered = directory / 'preview-stock.mp4'
    width, height = plan['width'], plan['height']
    width, height = plan['width'], plan['height']
    try:
        with TemporaryDirectory(dir=directory, prefix='stock-') as temporary:
            folder = Path(temporary)
            pieces = []
            cursor = 0

            def encode_piece(number, source_path, video_index, first, last, *, stock_entry=None):
                length = last - first
                filters = [f'fps={FPS},trim=start_frame={first}:end_frame={last}']
                if stock_entry:
                    filters += [
                        f'scale={width}:{height}:force_original_aspect_ratio=increase:force_divisible_by=2',
                        f'crop={width}:{height}', 'setsar=1',
                    ]
                    captions = []
                    start_frame = stock_entry['at']
                    end_frame = start_frame + length
                    for cue in plan['captions']:
                        start = max(start_frame, cue['start'])
                        end = min(end_frame, cue['end'])
                        if start < end:
                            captions.extend([
                                str(len(captions) // 3 + 1),
                                f'{clock(start - start_frame)} --> {clock(end - start_frame)}',
                                cue['text'], '',
                            ])
                    if captions:
                        caption_file = f'stock-captions-{number:04}.srt'
                        (folder / caption_file).write_text('\n'.join(captions) + '\n', encoding='utf-8')
                        filters.append(SUBTITLES.replace('captions.srt', caption_file))
                filters.append('format=yuv420p')
                piece = folder / f'{number:04}.mp4'
                run([
                    'ffmpeg', '-v', 'error', '-nostdin', *LOCAL, '-i', str(source_path),
                    '-map', f'0:{video_index}', '-vf', ','.join(filters),
                    '-frames:v', str(length), '-an',
                    *ENCODE, '-r', str(FPS), '-pix_fmt', 'yuv420p',
                    '-map_metadata', '-1', '-map_chapters', '-1', str(piece),
                ], cwd=folder)
                stream = next((item for item in probe(piece)['streams']
                               if item['codec_type'] == 'video'), None)
                if not stream or int(stream.get('nb_frames', 0)) != length:
                    raise ValueError(f'B-roll render segment {number} did not retain its requested frame count.')
                pieces.append(piece.name)

            number = 0
            for entry in entries:
                if cursor < entry['at']:
                    encode_piece(number, preview, 0, cursor, entry['at'])
                    number += 1
                source = sources[entry['source_id']]
                encode_piece(number, source['path'], source['video']['index'],
                             entry['source_in'], entry['source_out'], stock_entry=entry)
                number += 1
                cursor = entry['at'] + entry['source_out'] - entry['source_in']
            if cursor < plan['duration_frames']:
                encode_piece(number, preview, 0, cursor, plan['duration_frames'])

            concat = folder / 'join.ffconcat'
            concat.write_text(''.join(f"file '{name}'\n" for name in pieces), encoding='ascii')
            video_only = folder / 'stock-video.mp4'
            run([
                'ffmpeg', '-v', 'error', '-nostdin', '-f', 'concat', '-safe', '1',
                *LOCAL, '-i', str(concat), '-vf',
                f'fps={FPS},trim=end_frame={plan["duration_frames"]},format=yuv420p',
                *ENCODE, '-r', str(FPS), '-pix_fmt', 'yuv420p',
                '-map_metadata', '-1', '-map_chapters', '-1', str(video_only),
            ], cwd=folder)
            video = next((item for item in probe(video_only)['streams']
                          if item['codec_type'] == 'video'), None)
            if not video or int(video.get('nb_frames', 0)) != plan['duration_frames']:
                raise ValueError('B-roll revision did not retain the complete edit duration.')
            run([
                'ffmpeg', '-v', 'error', '-nostdin', *LOCAL,
                '-i', str(video_only), *LOCAL, '-i', str(preview),
                '-map', '0:v:0', '-map', '1:a:0', '-c:v', 'copy', '-c:a', 'copy',
                '-movflags', '+faststart', '-map_metadata', '-1', '-map_chapters', '-1',
                str(rendered),
            ])
        rendered.replace(preview)
    finally:
        rendered.unlink(missing_ok=True)


def render(plan, directory, plates, assets=None, sound_cue=None, sound_cue_frame=None,
           sound_cue_gain_db=None, progress=None):
    sources = {s['id']: s for s in plan['sources']}
    subtitles_filter = None
    if plan.get('motion_effects') and plan['captions']:
        subtitles_filter = studio_subtitles(plan.get('treatment') == 'thermal-evidence') if assets else SUBTITLES
        plan = dict(plan, captions=[])
    if progress:
        progress('Rendering the source edit locally', 35)
    if assets:
        render_studio(plan, directory, plates, sources[plan['timeline'][0]['source_id']], assets)
    elif plan['theme'] == THEME:
        render_theme(plan, directory, plates, sources[plan['timeline'][0]['source_id']])
    else:
        with TemporaryDirectory(dir=directory, prefix='render-') as temporary:
            folder = Path(temporary)
            manifest = []
            effects = {m['at']: m['effects'] for m in plan.get('picture_moves', [])}
            position = 0
            for number, (sid, start, end, _) in enumerate(slices(plan)):
                name = f'{number:04}.mov'
                segment(sources[sid], start, end, plan, folder / name, effects.get(position, ()))
                position += end - start
                manifest.extend([f"file '{name}'", f'duration {(end - start) / FPS:.9f}'])
            (folder / 'join.ffconcat').write_text('\n'.join(manifest) + '\n', encoding='ascii')
            args = ['ffmpeg', '-v', 'error', '-nostdin', '-filter_threads', '2', '-f', 'concat',
                    '-safe', '1', *LOCAL, '-i', str(folder / 'join.ffconcat')]
            args += ['-vf', SUBTITLES, *ENCODE] if plan['captions'] else ['-c:v', 'copy']
            run([*args, *FINAL], cwd=directory)
    if progress and any(e['track'] == 'V3' for e in plan['timeline']):
        progress('Compositing selected B-roll while retaining source audio', 70)
    render_stock_layers(plan, directory)
    if plan.get('motion_effects'):
        from .motion import composite
        if progress:
            progress('Rendering motion presets', 75)
        composite(plan, directory, subtitles_filter)
    if sound_cue:
        if progress:
            progress('Mixing the requested local sound cue', 78)
        mix_sound_cue(directory / 'preview.mp4', sound_cue, plan['duration_frames'],
                      sound_cue_frame, sound_cue_gain_db)


def review(plan, directory):
    preview = directory / 'preview.mp4'
    info = probe(preview)
    video = next((s for s in info['streams'] if s['codec_type'] == 'video'), {})
    audio = next((s for s in info['streams'] if s['codec_type'] == 'audio'), {})
    if ((video.get('width'), video.get('height')) != (plan['width'], plan['height'])
            or int(video.get('nb_frames', 0)) != plan['duration_frames'] or not audio):
        raise ValueError(f'Render failed size, frame count, or audio stream check: {video.get("nb_frames")} frames.')
    import subprocess
    diagnostics = subprocess.run(
        ['ffmpeg', '-hide_banner', '-nostats', '-xerror', *LOCAL, '-i', str(preview),
         '-vf', 'blackdetect=d=0.2:pix_th=0.08,freezedetect=n=-55dB:d=1',
         '-af', 'silencedetect=noise=-48dB:d=0.25,volumedetect', '-f', 'null', '-'],
        capture_output=True, check=True).stderr.decode(errors='replace')
    flags = [line.split('] ', 1)[-1].strip() for line in diagnostics.splitlines()
             if re.search(r'black_start:|freeze_start:|freeze_end:|silence_start:|silence_end:|'
                          r'mean_volume:|max_volume:', line)]
    positions = {0, plan['duration_frames'] - 1}
    for entry in plan['timeline']:
        for boundary in [entry['at'], entry['at'] + entry['source_out'] - entry['source_in']]:
            positions.update(n for n in (boundary - 1, boundary) if 0 <= n < plan['duration_frames'])
    for effect in plan.get('motion_effects', []):
        positions.update((effect['at'], effect['at']+effect['length']//2,
                          effect['at']+effect['length']-1))
    for cue in plan['captions'][:1]:
        positions.add((cue['start'] + cue['end']) // 2)
    frames = directory / 'review-frames'
    frames.mkdir()
    for position in sorted(positions):
        run(['ffmpeg', '-v', 'error', '-ss', f'{position / FPS:.9f}', *LOCAL, '-i', str(preview),
             '-vf', 'scale=240:-2', '-frames:v', '1', '-threads', '1', str(frames / f'{position:06}.jpg')])
    return flags


def correct_black_cutaways(plan, directory, diagnostics):
    """One conservative revision. Keep the first render unless blackout duration improves."""
    from .media import write_json
    from .plan import validate

    def blackouts(flags):
        spans = []
        for line in flags:
            match = re.search(r'black_start:([\d.]+)\s+black_end:([\d.]+)', line)
            if match:
                spans.append(tuple(round(float(t)*FPS) for t in match.groups()))
        return spans

    if plan.get('theme') or plan.get('finish'):
        return diagnostics, 'Automatic correction skipped for continuous themed edits.'
    spans = blackouts(diagnostics)
    remove = []
    for cut in plan['timeline']:
        if cut['operation'] == 'local_broll':
            length = cut['source_out'] - cut['source_in']
            if any(min(b, cut['at']+length)-max(a, cut['at']) >= max(FPS//2, length*.8)
                   for a, b in spans):
                remove.append(cut)
    if not remove:
        return diagnostics, 'No local cutaway met the automatic blackout correction threshold.'
    revised = dict(plan, timeline=[e for e in plan['timeline'] if e not in remove])
    validate(revised, revised['sources'])
    with TemporaryDirectory(dir=directory, prefix='correction-') as staging:
        folder = Path(staging)
        subtitles(revised, folder)
        render(revised, folder, {})
        # Preserve the original encoded mix, including any sidechain-processed music.
        run(['ffmpeg', '-v', 'error', '-nostdin', *LOCAL, '-i', str(folder / 'preview.mp4'),
             *LOCAL, '-i', str(directory / 'preview.mp4'), '-map', '0:v:0', '-map', '1:a:0',
             '-c', 'copy', '-movflags', '+faststart', str(folder / 'checked.mp4')])
        (folder / 'checked.mp4').replace(folder / 'preview.mp4')
        checked = review(revised, folder)
        after = blackouts(checked)
        if (sum(b-a for a, b in after) >= sum(b-a for a, b in spans)
                or any(not any(a >= x-1 and b <= y+1 for x, y in spans) for a, b in after)
                or sum('freeze_start:' in f for f in checked) > sum('freeze_start:' in f for f in diagnostics)):
            return diagnostics, 'Needs review. Blackout correction did not improve the checks. First draft retained.'
        archive = directory / 'before-correction'
        archive.mkdir()
        if revised.get('motion_effects'):
            (directory / 'motion').rename(archive / 'motion')
            (folder / 'motion').rename(directory / 'motion')
        for name in ('preview.mp4', 'review-frames', 'edit-plan.json'):
            (directory / name).rename(archive / name)
        for name in ('preview.mp4', 'review-frames'):
            (folder / name).rename(directory / name)
        write_json(directory / 'edit-plan.json', revised)
        plan.update(revised)
        times = ', '.join(clock(e['at']) for e in remove)
        return checked, f'Removed black local cutaways at {times}. First draft saved in before-correction.'
