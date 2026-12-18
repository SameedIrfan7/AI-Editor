"""Offline studio assets for the opt-in tech finish."""

import hashlib
import math
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
import wave

from .media import LOCAL, digest, run
from .plan import FPS

MODEL = 'rvm_mobilenetv3_fp32.onnx'
CUTAWAY_STYLE = ('Clean product visualization, 3D macro render on a pale blue-gray studio surface,'
                 ' navy electronics, soft shadows, simple composition, subject centered, no lettering')
CLIP_ART = {
    'office': ('Photoreal empty minimalist white office interior, bright diffused daylight, frosted window'
               ' on the left, pale beige and white subtle decor, light oak and one plant, clean empty'
               ' center behind a standing presenter, vertical composition, softly defocused', 512, 896),
    'chip_heat': ('A single square dark navy processor with fine metal pins, viewed from a low macro angle,'
                  ' subtle amber light glowing on the processor to suggest heat. ' + CUTAWAY_STYLE, 512, 320),
    'thermal_throttling': ('A single square dark navy processor on a miniature pale blue circuit board,'
                           ' a subtle teal highlight on one edge. ' + CUTAWAY_STYLE, 512, 320),
}


def model_image(slot, destination, model, executable, cache, fingerprint, *, fast=False, backend=None, art=None):
    from PIL import Image, ImageStat

    prompt, width, height = art or CLIP_ART[slot]
    steps = 20
    if fast:
        if not art:width, height = (320, 512) if slot == 'office' else (384, 256)
        steps = 8
    options = ['--backend', backend, '--flash-attn', 'off'] if backend else []
    negative = 'words, letters, numbers, watermark, people'
    key = hashlib.sha256(f'{fingerprint}:{prompt}:{negative}:{width}:{height}:314:{steps}:{backend}'.encode()).hexdigest()
    cache.mkdir(exist_ok=True)
    saved = cache / f'{key}.png'
    if not saved.is_file():
        with TemporaryDirectory(dir=cache) as temporary:
            output = Path(temporary) / 'generated.png'
            run([str(executable), '-m', str(model), '-p', prompt, '-n', negative,
                 '-W', str(width), '-H', str(height), '--steps', str(steps), '--seed', '314',
                 '--threads', '4', *options, '-o', str(output)], timeout=1800)
            with Image.open(output) as image:
                if image.size != (width, height):
                    raise ValueError(f'Unexpected generated image size for {slot}: {image.size}')
                if max(ImageStat.Stat(image.convert('RGB')).stddev) < 3:
                    raise ValueError(f'Local model returned a near-uniform image for {slot}; check the compute backend.')
            with Image.open(output) as image:
                image.verify()
            output.replace(saved)
    shutil.copyfile(saved, destination)


def office_plate(path, background, width, height):
    from PIL import Image, ImageOps
    if background:
        with Image.open(background) as image:
            ImageOps.fit(image.convert('RGB'), (width, height)).save(path)
        return
    design = '''<svg xmlns="http://www.w3.org/2000/svg" width="540" height="960" viewBox="0 0 540 960">
    <defs>
      <linearGradient id="wall"><stop stop-color="#F9FBFA"/><stop offset="1" stop-color="#E3E9EB"/></linearGradient>
      <linearGradient id="glass" x2="1" y2="1"><stop stop-color="#E3EEF5"/><stop offset="1" stop-color="#FAFDFC"/></linearGradient>
      <linearGradient id="floor" x2="0" y2="1"><stop stop-color="#E5E4DC"/><stop offset="1" stop-color="#C8C5BE"/></linearGradient>
    </defs>
    <rect width="540" height="960" fill="url(#wall)"/>
    <path d="M0 0h178L0 278z" fill="#FDFCFA"/>
    <path d="M0 56l154 15v525L0 674z" fill="#fff"/>
    <path d="M0 76l140 13v495L0 651z" fill="url(#glass)"/>
    <path d="M77 83v533M0 326l140-16" stroke="#FDFDFB" stroke-width="9"/>
    <path d="M0 752l540-65v273H0z" fill="url(#floor)"/>
    <path d="M0 747l540-64" stroke="#D8DCDA" stroke-width="7"/>
    <rect x="396" y="445" width="125" height="248" rx="4" fill="#D9D9D1"/>
    <rect x="390" y="437" width="136" height="16" rx="4" fill="#B6A992"/>
    <path d="M400 561h115" stroke="#BDBDB3" stroke-width="3"/>
    <path d="M460 437q20-31 4-75m-5 40q-30-7-40-31 32 0 43 22m2-13q13-32 43-25-13 29-41 34"
          fill="#71857C" stroke="#8A9B90" stroke-width="3"/>
    <path d="M445 414h34l-6 23h-22z" fill="#AD9E8B"/>
    </svg>'''
    with TemporaryDirectory(dir=path.parent) as temporary:
        svg = Path(temporary) / 'office.svg'
        svg.write_text(design)
        with Image.open(subprocess_image(svg, Path(temporary) / 'office.png')) as image:
            from PIL import ImageFilter
            image.convert('RGB').filter(ImageFilter.GaussianBlur(5)).resize((width, height)).save(path)


def subprocess_image(source, output):
    run(['ffmpeg', '-v', 'error', *LOCAL, '-i', str(source), '-frames:v', '1',
         '-threads', '1', str(output)])
    return output


def matte(source, directory, cache, model, length):
    """Track a foreground matte across frames and keep it as a separate asset."""
    import numpy as np
    import onnxruntime as ort

    from .media import display_size
    original_width, original_height = display_size(source)
    factor = min(1, 960 / max(original_width, original_height))
    width, height = [max(2, int(n * factor) // 2 * 2) for n in (original_width, original_height)]
    key = f'{source["sha256"]}-{digest(model)}-{length}-{width}x{height}-2'
    saved = cache / f'{key}.mov'
    output = directory / 'presenter-matte.mov'
    if saved.is_file():
        shutil.copyfile(saved, output)
        return output
    ort.disable_telemetry_events()
    options = ort.SessionOptions()
    options.intra_op_num_threads = 3
    options.inter_op_num_threads = 1
    session = ort.InferenceSession(str(model), sess_options=options, providers=['CPUExecutionProvider'])
    expected = {'src', 'r1i', 'r2i', 'r3i', 'r4i', 'downsample_ratio'}
    if {item.name for item in session.get_inputs()} != expected:
        raise ValueError('Matting model does not have the expected Robust Video Matting inputs.')
    recurrent = [np.zeros((1, 1, 1, 1), dtype=np.float32) for _ in range(4)]
    ratio = np.array([min(1., 256 / max(width, height))], dtype=np.float32)
    decode = ['ffmpeg', '-v', 'error', '-nostdin', '-filter_threads', '2', *LOCAL, '-i', source['path'],
              '-map', f'0:{source["video"]["index"]}', '-vf', f'fps={FPS},scale={width}:{height}',
              '-frames:v', str(length), '-pix_fmt', 'rgb24', '-threads', '1', '-f', 'rawvideo', '-']
    encode = ['ffmpeg', '-v', 'error', '-nostdin', '-f', 'rawvideo', '-pix_fmt', 'rgba',
              '-video_size', f'{width}x{height}', '-r', str(FPS), '-i', '-', '-c:v',
              'prores_ks', '-profile:v', '4', '-pix_fmt', 'yuva444p10le', '-threads', '3', str(output)]
    with subprocess.Popen(decode, stdout=subprocess.PIPE) as reader, subprocess.Popen(encode, stdin=subprocess.PIPE) as writer:
        try:
            for _ in range(length):
                raw = reader.stdout.read(width * height * 3)
                if len(raw) != width * height * 3:
                    raise ValueError('Source ended before the last planned matte frame.')
                pixels = np.frombuffer(raw, dtype=np.uint8).reshape(height, width, 3)
                inputs = {f'r{i}i': value for i, value in enumerate(recurrent, 1)}
                inputs.update(src=pixels.transpose(2, 0, 1)[None].astype(np.float32) / 255,
                              downsample_ratio=ratio)
                foreground, alpha, *recurrent = session.run(['fgr', 'pha', 'r1o', 'r2o', 'r3o', 'r4o'], inputs)
                rgba = np.empty((height, width, 4), dtype=np.uint8)
                rgba[:, :, :3] = np.rint(np.clip(foreground[0].transpose(1, 2, 0), 0, 1) * 255)
                rgba[:, :, 3] = np.rint(np.clip(alpha[0, 0], 0, 1) * 255)
                writer.stdin.write(rgba.tobytes())
            writer.stdin.close()
            if reader.wait() or writer.wait():
                raise ValueError('FFmpeg could not prepare the transparent presenter.')
        except BaseException:
            reader.kill()
            writer.kill()
            raise
    with TemporaryDirectory(dir=cache) as temporary:
        pending = Path(temporary) / 'matte.mov'
        shutil.copyfile(output, pending)
        pending.replace(saved)
    return output


def audio_tracks(plan, directory, source):
    import numpy as np

    rate = 48_000
    length = plan['duration_frames'] * (rate // FPS)
    bed = np.zeros(length)
    accents = np.zeros(length)
    # Original four-chord electric-key pattern and a gentle low pulse.
    chords = ((48, 55, 59, 62), (45, 52, 55, 60), (41, 48, 52, 55), (43, 50, 53, 59))
    for step, start in enumerate(range(0, length, int(rate * .375))):
        chord = chords[step // 8 % len(chords)]
        note = chord[(0, 2, 1, 3, 1, 2, 3, 2)[step % 8]]
        duration = min(int(rate * 1.05), length - start)
        t = np.arange(duration) / rate
        hz = 440 * 2 ** ((note - 69) / 12)
        phase = 2 * math.pi * hz * t
        envelope = (1 - np.exp(-t * 42)) * np.exp(-t * 4.2)
        bed[start:start + duration] += .024 * envelope * (np.sin(phase) + .23 * np.sin(2 * phase + .24))
    for entry in plan['timeline']:
        if entry['track'] != 'V2':
            continue
        rising = entry['operation'] == 'chip_heat'
        onset = entry['at'] * rate // FPS
        duration = min(int(rate * .46), length - onset)
        t = np.arange(duration) / rate
        first, last = (210, 490) if rising else (390, 110)
        phase = 2 * math.pi * (first * t + (last - first) * t ** 2 / .92)
        envelope = np.sin(math.pi * t / .46) ** 2
        accents[onset:onset + duration] += .045 * envelope * (np.sin(phase) + .14 * np.sin(2 * phase))
    t = np.arange(length) / rate
    bed *= np.minimum(1, t / .5) * np.clip((length / rate - t) / .65, 0, 1)
    paths = {}
    for key, samples in [('music', bed), ('accents', accents)]:
        path = directory / f'{key}.wav'
        with wave.open(str(path), 'wb') as output:
            output.setnchannels(1)
            output.setsampwidth(2)
            output.setframerate(rate)
            output.writeframes(np.rint(samples * 32767).astype('<i2').tobytes())
        paths[key] = path
    ducked = directory / 'music-ducked.wav'
    run(['ffmpeg', '-v', 'error', *LOCAL, '-i', str(paths['music']), *LOCAL, '-i', source['path'],
         '-filter_complex', f'[1:{source["audio"]["index"]}]aresample=48000:async=1:first_pts=0,'
         'aformat=channel_layouts=stereo[key];[0:a]aformat=channel_layouts=stereo[music];'
         '[music][key]sidechaincompress=threshold=0.028:ratio=3:attack=20:release=230[bed]',
         '-map', '[bed]', str(ducked)])
    paths['music'] = ducked
    return paths
