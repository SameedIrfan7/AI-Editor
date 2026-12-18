"""Inspect local reference cuts and soundtrack. Sound tags are candidate evidence."""

import argparse
import csv
import json
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

import numpy as np
import onnxruntime as ort
from PIL import Image, ImageDraw


def command(*args):
    return subprocess.run([str(a) for a in args], check=True, capture_output=True)


def analyze(source, output, session, labels):
    output.mkdir(parents=True, exist_ok=True)
    probe = json.loads(command('ffprobe', '-v', 'error', '-show_streams', '-show_format',
                               '-of', 'json', source).stdout)
    duration = float(probe['format']['duration'])
    scene = command('ffmpeg', '-hide_banner', '-nostdin', '-i', source, '-an',
                    '-filter_threads', 1, '-vf', r"select=gt(scene\,0.23),showinfo",
                    '-f', 'null', '-').stderr.decode(errors='replace')
    cuts = sorted({round(float(t), 2) for t in re.findall(r'\bpts_time:([\d.]+)', scene)})
    data = command('ffmpeg', '-v', 'error', '-nostdin', '-i', source, '-vn', '-ac', 2,
                   '-ar', 16000, '-f', 'f32le', '-').stdout
    stereo = np.frombuffer(data, dtype='<f4').reshape(-1, 2)
    mono = stereo.mean(axis=1)
    side = (stereo[:, 0] - stereo[:, 1]) / 2
    model_input = session.get_inputs()[0]
    tensor = mono[None, :] if len(model_input.shape) == 2 else mono
    values = session.run(None, {model_input.name: tensor})
    scores = next(v.reshape(-1, len(labels)) for v in values if v.ndim >= 2 and v.shape[-1] == len(labels))
    observations = []
    for at in np.arange(0, duration, 2):
        window = scores[int(at / .48):int((at + 2) / .48)]
        if not len(window):
            continue
        top = window.max(axis=0)
        indices = np.argsort(top)[-5:][::-1]
        sound = side[int(at * 16000):int((at + 2) * 16000)]
        total = mono[int(at * 16000):int((at + 2) * 16000)]
        observations.append({'at': float(at), 'tags': {labels[i]: round(float(top[i]), 2) for i in indices},
                             'mix_rms_db': round(float(10 * np.log10(np.mean(total ** 2) + 1e-12)), 1),
                             'side_rms_db': round(float(10 * np.log10(np.mean(sound ** 2) + 1e-12)), 1)})
    db = command('ffmpeg', '-hide_banner', '-nostdin', '-i', source, '-vn', '-af',
                 'ebur128=peak=true', '-f', 'null', '-').stderr.decode(errors='replace').split('Summary:')[-1]
    frames = sorted({*range(0, int(duration), 3), *(t + .12 for t in cuts if t + .12 < duration)})
    with TemporaryDirectory(dir=output) as tmp:
        for first in range(0, len(frames), 36):
            batch = frames[first:first + 36]
            cols = 9
            sheet = Image.new('RGB', (cols * 140, ((len(batch) + cols - 1) // cols) * 274), '#182732')
            draw = ImageDraw.Draw(sheet)
            for index, at in enumerate(batch):
                pic = Path(tmp) / 'frame.jpg'
                command('ffmpeg', '-y', '-v', 'error', '-ss', f'{at:.3f}', '-i', source,
                        '-vf', 'scale=140:250:force_original_aspect_ratio=decrease',
                        '-frames:v', 1, '-threads', 1, pic)
                with Image.open(pic) as frame:
                    x, y = index % cols * 140, index // cols * 274
                    sheet.paste(frame, (x, y))
                    draw.text((x + 5, y + 250), f'{at:05.2f}s', fill='white')
            sheet.save(output / f'frames-{first // 36 + 1}.jpg', quality=91)
    payload = {'duration': duration, 'scene_candidates': cuts, 'audio': observations, 'loudness': db.strip()}
    (output / 'measurements.json').write_text(json.dumps(payload, indent=2))
    print(f'{source.name}: {duration:.2f}s, {len(cuts)} detected visual cuts', flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('files', type=Path, nargs='+')
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--model', type=Path, required=True)
    parser.add_argument('--labels', type=Path, required=True)
    args = parser.parse_args()
    ort.disable_telemetry_events()
    options = ort.SessionOptions()
    options.intra_op_num_threads = 2
    session = ort.InferenceSession(str(args.model), options, providers=['CPUExecutionProvider'])
    with args.labels.open() as stream:
        labels = [row['display_name'] for row in csv.DictReader(stream)]
    for file in args.files:
        analyze(file, args.out / file.stem, session, labels)
