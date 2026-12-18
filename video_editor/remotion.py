"""Explicit Remotion command. Project renderers stay outside automatic model selection."""
import json
from pathlib import Path
import shutil
import subprocess
from .capabilities import load_registry, available_capabilities

PROJECT = Path(__file__).resolve().parents[1] / 'remotion'

def run_local(args):
    tools, _ = available_capabilities(load_registry())
    required = {'ffmpeg', 'remotion-video'}
    if not required.issubset({t['id'] for t in tools}):
        raise ValueError('The local ffmpeg and remotion-video registrations are required.')
    node = shutil.which('node')
    if not node or not (PROJECT / 'node_modules/remotion/package.json').is_file():
        raise ValueError('Install the pinned Remotion packages in the remotion directory first.')
    registration = json.loads((PROJECT / 'renderer.json').read_text())
    if registration.get('id') != 'remotion-local' or registration.get('status') != 'installed':
        raise ValueError('Project renderer remotion-local is unavailable.')
    cmd = [node, 'render.cjs', args.action, args.composition]
    if args.action != 'list':
        if not args.out or args.out.is_symlink() or args.out.exists():
            raise ValueError('Choose a new --out path for this version.')
        if args.action == 'render' and args.out.suffix.lower() != '.mp4':
            raise ValueError('The render destination must be an MP4.')
        cmd.append(str(args.out.resolve()))
    if args.frames is not None:
        if args.action != 'proof':
            raise ValueError('--frames applies to proof only.')
        cmd.append(args.frames)
    result = subprocess.run(cmd, cwd=PROJECT)
    if result.returncode:
        raise RuntimeError(f'Remotion exited with code {result.returncode}.')
