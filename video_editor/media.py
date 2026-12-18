"""Offline probing and content-addressed proxy analysis."""

import hashlib
import json
import math
import os
from pathlib import Path
import re
from statistics import mean
import subprocess
from tempfile import NamedTemporaryFile

MEDIA = frozenset('.mp4 .m4v .mov .mkv .webm .avi .mts .m2ts .mpg .mpeg .wav .mp3 .m4a .aac .flac .ogg .opus'.split())
IMAGES = frozenset('.png .jpg .jpeg .webp .bmp .tiff'.split())
LOCAL = ['-protocol_whitelist', 'file,pipe']
VERSION = 'proxy-4-verified-speech'


def run(args, **options):
    proc = subprocess.run(args, capture_output=True, **options)
    if proc.returncode:
        error = proc.stderr.decode(errors='replace').strip()
        raise ValueError(f'{Path(args[0]).name} failed ({proc.returncode}): {error[-1800:]}')
    return proc.stdout


def write_json(path, value):
    with NamedTemporaryFile('w', encoding='utf-8', dir=path.parent, delete=False) as stream:
        temporary = Path(stream.name)
        try:
            json.dump(value, stream, indent=2, ensure_ascii=False, allow_nan=False)
            stream.write('\n')
            stream.flush()
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def probe(path):
    return json.loads(run(['ffprobe', '-v', 'error', *LOCAL, '-show_streams', '-show_format', '-of', 'json', str(path)]))


def duration(stream, info):
    value = stream.get('duration')
    if value in (None, 'N/A'):
        tags = stream.get('tags', {})
        stamp = next((val for key, val in tags.items() if key.upper() == 'DURATION'), None)
        if stamp:
            hours, minutes, seconds = map(float, stamp.split(':'))
            value = 3600 * hours + 60 * minutes + seconds
        else:
            value = info.get('format', {}).get('duration')
    try:
        return max(0.0, float(value))
    except (TypeError, ValueError):
        return 0.0


def inspect(path, role):
    path = path.resolve(strict=True)
    if not path.is_file():
        raise ValueError(f'Expected a regular media file: {path}')
    info = probe(path)
    video = next((s for s in info['streams'] if s['codec_type'] == 'video'
                  and not s.get('disposition', {}).get('attached_pic')), None)
    audio = next((s for s in info['streams'] if s['codec_type'] == 'audio'), None)
    if not (video or audio):
        raise ValueError(f'No audio or video stream: {path.name}')
    checksum = digest(path)
    result = {
        'id': hashlib.sha256(f'{checksum}:{path}'.encode()).hexdigest()[:20],
        'sha256': checksum, 'path': str(path), 'role': role,
        'file_mtime': path.stat().st_mtime, 'duration': duration(video or audio, info),
        'format_start': info['format'].get('start_time', '0'),
        'video': None, 'audio': None,
    }
    for kind, stream in [('video', video), ('audio', audio)]:
        if stream:
            result[kind] = {key: stream.get(key) for key in (
                'index', 'codec_name', 'time_base', 'start_time', 'duration_ts', 'avg_frame_rate',
                'r_frame_rate', 'width', 'height', 'sample_aspect_ratio', 'color_space',
                'color_range', 'color_transfer', 'color_primaries', 'sample_rate')}
    if video:
        rotation = next((sd['rotation'] for sd in video.get('side_data_list', []) if 'rotation' in sd),
                        video.get('tags', {}).get('rotate', 0))
        result['video']['rotation'] = int(rotation)
    return result


def display_size(source):
    video = source['video']
    width, height = video['width'], video['height']
    sar = video.get('sample_aspect_ratio')
    if sar and sar not in ('N/A', '0:1'):
        numerator, denominator = map(int, sar.split(':'))
        if denominator:
            width = round(width * numerator / denominator)
    return (height, width) if video['rotation'] % 180 else (width, height)


class Analyzer:
    def __init__(self, cache, model_path):
        self.cache = cache
        self.model = None
        self.model_key = 'no-transcription'
        self.status = 'No local Whisper runtime/model configured.'
        if not model_path:
            return
        from importlib.metadata import version
        os.environ['HF_HUB_OFFLINE'] = '1'
        try:
            import onnxruntime
            onnxruntime.disable_telemetry_events()
            from faster_whisper import WhisperModel
            directory = Path(model_path).resolve(strict=True)
            files = ['model.bin', 'config.json', 'tokenizer.json']
            self.model_key = ':'.join([version('faster-whisper'), version('ctranslate2'),
                                       *(digest(directory / name) for name in files)])
            self.model = WhisperModel(str(directory), device='cpu', compute_type='int8',
                                      local_files_only=True, cpu_threads=min(os.cpu_count() or 1, 4))
            self.status = f'Offline faster-whisper {version("faster-whisper")}, CPU int8.'
        except (ImportError, OSError, ValueError, RuntimeError) as error:
            self.model_key = 'no-transcription'
            self.status = f'Local Whisper unavailable: {error}'

    def analyze(self, source, *, transcribe=True):
        key = hashlib.sha256(f'{VERSION}:{self.model_key}:{source["sha256"]}:{transcribe}'.encode()).hexdigest()
        stored = self.cache / f'{key}.json'
        if stored.is_file():
            try:
                return json.loads(stored.read_text())
            except (ValueError, OSError):
                pass
        summary = {'shots': [], 'words': [], 'silences': [], 'warnings': [], 'pace': None}
        path = source['path']
        if source['video'] and source['duration'] > 0:
            try:
                summary.update(self.video_features(source))
            except ValueError as error:
                summary['warnings'].append(str(error))
        if source['audio'] and source['duration'] > 0:
            try:
                detect = ['ffmpeg', '-hide_banner', '-nostats', *LOCAL, '-i', path,
                          '-map', f'0:{source["audio"]["index"]}', '-af',
                          'silencedetect=noise=-43dB:d=0.45', '-vn', '-f', 'null', '-']
                proc = subprocess.run(detect, capture_output=True, check=True)
                summary['silences'] = [float(end) for end in re.findall(
                    rb'silence_end: ([\d.]+)', proc.stderr)]
                if self.model and transcribe:
                    summary['words'] = self.words(source)
            except (ValueError, RuntimeError, subprocess.CalledProcessError) as error:
                summary['warnings'].append(f'Audio analysis failed: {error}')
        if not summary['warnings']:
            write_json(stored, summary)
        return summary

    @staticmethod
    def video_features(source):
        # 96×54 grayscale at 4 fps. Keep one frame in memory even for movie-length input.
        args = ['ffmpeg', '-v', 'error', *LOCAL, '-i', source['path'], '-an', '-map',
                f'0:{source["video"]["index"]}', '-vf', 'fps=4,scale=96:54,format=gray',
                '-threads', '1', '-f', 'rawvideo', '-']
        starts = [0.0]
        peaks = []
        shot_motion = []
        previous = b''
        width = 96 * 54
        with subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as process:
            index = 0
            while frame := process.stdout.read(width):
                if previous and len(frame) == width:
                    difference = mean(abs(a - b) for a, b in zip(frame, previous))
                    time = index / 4
                    if difference >= 26 and time - starts[-1] >= 0.75 and time < source['duration'] - 0.4:
                        peaks.append(max(shot_motion, default=0))
                        starts.append(time)
                        shot_motion = []
                    else:
                        shot_motion.append(round(difference, 2))
                previous = frame
                index += 1
            if process.wait():
                raise ValueError(f'Could not analyze video proxy for {Path(source["path"]).name}.')
        peaks.append(max(shot_motion, default=0))
        ends = [*starts[1:], source['duration']]
        shots = [{'start': start, 'end': end, 'motion': strength}
                 for start, end, strength in zip(starts, ends, peaks)]
        return {'shots': shots, 'pace': round(mean(end - start for start, end in zip(starts, ends)), 2)}

    def words(self, source):
        import numpy as np
        args = ['ffmpeg', '-v', 'error', *LOCAL, '-i', source['path'], '-vn',
                '-map', f'0:{source["audio"]["index"]}', '-af', 'aresample=async=1:first_pts=0',
                '-ac', '1', '-ar', '16000', '-f', 's16le', '-']
        # Whisper's long-form decoder carries context across its internal windows.
        audio = np.frombuffer(run(args), dtype='<i2').astype(np.float32) / 32768
        segments, _ = self.model.transcribe(audio, language='en', word_timestamps=True,
                                            vad_filter=True, beam_size=3)
        segments=list(segments)
        # Short musical attacks can pass VAD. Seek independent evidence in the untrimmed mix.
        weak=[s for s in segments if questionable(s)]
        if weak:
            full,_=self.model.transcribe(audio,language='en',word_timestamps=True,
                     vad_filter=False,condition_on_previous_text=False,beam_size=3)
            confirmation=[s for s in full if not questionable(s)]
            segments=[s for s in segments if not questionable(s) or corroborated(s,confirmation)]
        words=[]
        for segment in segments:
            for word in segment.words:
                start=max(0.0,word.start)
                end=min(source['duration'],word.end)
                if math.isfinite(start) and math.isfinite(end) and start<end and word.word.strip():
                    words.append({'start': start, 'end': end, 'text': word.word.strip()})
        return words


def questionable(segment):
    words=segment.words or []
    certainty=mean([float(getattr(w,'probability',1.)) for w in words]) if words else 0
    return getattr(segment,'no_speech_prob',0)>.60 and (certainty<.62 or getattr(segment,'avg_logprob',0)<-1.0)


def corroborated(segment,other):
    tokens=lambda s:set(re.findall(r'\w+',s.text.casefold()))
    a=tokens(segment)
    return any(s.start<segment.end+1 and s.end>segment.start-1 and
               len(a&tokens(s))>=max(1,len(a)*.5) for s in other)


def default_model():
    root = Path.home() / '.cache/huggingface/hub/models--Systran--faster-whisper-base.en/snapshots'
    return next((p for p in sorted(root.glob('*')) if (p / 'model.bin').is_file()), None)
