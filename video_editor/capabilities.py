"""Load the user-level video capability registry without executing its contents."""

import json
import importlib.util
import os
from pathlib import Path
import re
import shutil

REGISTRY_PATH = Path.home() / '.local' / 'share' / 'video-toolkit' / 'registry.json'
REGISTRY_ENV = 'VIDEO_TOOLKIT_REGISTRY'


def load_registry(path=None):
    registry_path = Path(path or os.environ.get(REGISTRY_ENV, REGISTRY_PATH)).expanduser()
    try:
        registry = json.loads(registry_path.read_text(encoding='utf-8'))
    except (OSError, ValueError) as error:
        raise ValueError(f'Could not read the local video capability registry at {registry_path}: {error}') from None
    if not isinstance(registry, dict) or registry.get('schema_version') != 1:
        raise ValueError('The local video capability registry has an unsupported schema.')
    entries = registry.get('entries')
    capabilities = registry.get('capabilities')
    if not isinstance(entries, list) or not isinstance(capabilities, list):
        raise ValueError('The local video capability registry has an unsupported schema.')
    seen = set()
    for entry in entries:
        if (not isinstance(entry, dict)
                or not isinstance(entry.get('id'), str)
                or not re.fullmatch(r'[a-z0-9][a-z0-9-]{0,63}', entry['id'])
                or entry['id'] in seen
                or not isinstance(entry.get('upstream'), str) or not entry['upstream'].strip()
                or entry.get('status') not in {
                    'installed', 'reused', 'verified', 'reference-only', 'deduplicated', 'blocked'
                }
                or not isinstance(entry.get('version'), str) or not entry['version'].strip()
                or not isinstance(entry.get('license'), str) or not entry['license'].strip()):
            raise ValueError('The local video capability registry contains a malformed or duplicate entry.')
        seen.add(entry['id'])
    capability_ids = set()
    for capability in capabilities:
        if (not isinstance(capability, dict)
                or not isinstance(capability.get('id'), str)
                or not re.fullmatch(r'[a-z0-9][a-z0-9-]{0,63}', capability['id'])
                or capability['id'] in capability_ids
                or capability.get('kind') not in {'skill', 'cli', 'renderer', 'runtime'}
                or capability.get('status') not in {'installed', 'blocked'}
                or not isinstance(capability.get('version'), str) or not capability['version'].strip()
                or not isinstance(capability.get('supported_operations'), list)
                or any(not isinstance(value, str) or not value.strip()
                       for value in capability['supported_operations'])
                or not isinstance(capability.get('prerequisites'), list)
                or any(not isinstance(value, str) or not value.strip()
                       for value in capability['prerequisites'])
                or ('integration' in capability and not isinstance(capability['integration'], str))):
            raise ValueError('The local video capability registry contains a malformed or duplicate capability.')
        if capability['kind'] == 'skill' and not isinstance(capability.get('skill_path'), str):
            raise ValueError(f'Skill {capability["id"]} has no registered user-level skill path.')
        if capability['kind'] in {'cli', 'renderer'} and not isinstance(capability.get('command'), str):
            raise ValueError(f'Tool {capability["id"]} has no registered command.')
        if (capability['kind'] == 'runtime'
                and (not isinstance(capability.get('module'), str)
                     or not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*', capability['module']))):
            raise ValueError(f'Runtime capability {capability["id"]} has no registered module.')
        capability_ids.add(capability['id'])
    return registry


def available_capabilities(registry):
    available = []
    unavailable = []
    for entry in registry['capabilities']:
        if entry['status'] != 'installed':
            unavailable.append({
                'id': entry['id'],
                'status': entry['status'],
                'reason': entry.get('availability_note', 'Registered as reference material only.'),
            })
            continue
        if entry['kind'] == 'skill':
            installed = (Path(entry['skill_path']).expanduser() / 'SKILL.md').is_file()
        elif entry['kind'] == 'runtime':
            installed = importlib.util.find_spec(entry['module']) is not None
        else:
            command = entry['command']
            installed = bool(shutil.which(command) or (Path(command).is_absolute() and Path(command).is_file()))
        if installed:
            available.append({
                'id': entry['id'],
                'kind': entry['kind'],
                'version': entry['version'],
                'supported_operations': entry['supported_operations'],
                'prerequisites': entry['prerequisites'],
                'integration': entry.get('integration', 'advisory-only'),
            })
        else:
            unavailable.append({
                'id': entry['id'],
                'status': 'missing-prerequisite',
                'reason': 'A registered command or user-level skill file is no longer available.',
            })
    return available, unavailable


def verify_studio_runtime(runtime):
    """Companion registry for isolated, project-only runtimes (like remotion/renderer.json)."""
    from .media import digest
    root=Path(__file__).resolve().parents[1]
    registry=json.loads(Path(__file__).with_name('local-runtimes.json').read_text())
    spec=next((x for x in registry if x['id']==runtime and x['status']=='installed'),None)
    if not spec or not spec['files']:raise ValueError('The local runtime has not been registered.')
    for key,expected in spec['files'].items():
        path=(root/key).resolve()
        if not path.is_relative_to(root/'.cache') or not path.is_file() or digest(path)!=expected:
            raise ValueError('Missing or changed local model files for '+runtime)
    return spec
