"""Loopback-only editing dashboard for validated local edit plans."""

from copy import deepcopy
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import html
import ipaddress
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
from tempfile import TemporaryFile
from threading import Event, RLock, Thread
import time
from urllib.parse import parse_qs, unquote, urlsplit
from uuid import uuid4

from . import dashboard, filmcraft
from .media import inspect, write_json
from .plan import FPS, frame_count, validate
from .stock import PEXELS_LICENSE, PexelsProvider, StockProviderError, generic_query, orientation

ROOT = Path(__file__).resolve().parent.parent
MAX_REQUEST_BYTES = 16_384


class JobCancelled(RuntimeError):
    """A user canceled a local review job."""


class ReviewWorkspace:
    def __init__(self, plan_path, output, cache, *, provider_factory=PexelsProvider,
                 process_factory=subprocess.Popen, render_initial=True):
        self.plan_path = Path(plan_path).resolve(strict=True)
        self.output = Path(output).resolve()
        if self.output.exists() or Path(output).is_symlink():
            raise ValueError(f'Output already exists. Pick a new directory: {self.output}')
        self.cache = Path(cache).resolve()
        self.provider_factory = provider_factory
        self.process_factory = process_factory
        self.plan = json.loads(self.plan_path.read_text(encoding='utf-8'))
        if not isinstance(self.plan, dict) or not isinstance(self.plan.get('sources'), list):
            raise ValueError('The supplied file is not an edit plan with a source catalog.')
        sources = []
        for entry in self.plan['sources']:
            if not isinstance(entry, dict) or entry.get('role') not in ('raw', 'avatar', 'stock'):
                raise ValueError('Malformed source record.')
            sources.append(inspect(Path(entry['path']), entry['role']))
        validate(self.plan, sources)
        self._assert_output_separate(sources)
        self.output.mkdir(parents=True)
        self.cache.mkdir(parents=True, exist_ok=True)
        self.session = uuid4().hex
        self.stock_dir = self.cache / 'review-stock' / self.session
        self.stock_dir.mkdir(parents=True)
        self.progress_dir = self.stock_dir / 'progress'
        self.progress_dir.mkdir()
        self.token = uuid4().hex
        self.lock = RLock()
        self.jobs = {}
        self.active_job = None
        self.revision = 0
        self.targeted_passes = 0
        self.latest_preview = None
        self.latest_project = None
        self.quality_flags = []
        self.audio_diagnostics = []
        self.current_plan_path = self.output / 'edit-plan.json'
        write_json(self.current_plan_path, self.plan)
        self._write_sources()

    def _assert_output_separate(self, sources):
        if any(self.output == Path(source['path']) or self.output in Path(source['path']).parents
               for source in sources):
            raise ValueError('Review output must be separate from all source media.')

    def _write_sources(self):
        credits = self.plan.get('stock_credits', [])
        write_json(self.output / 'sources.json', credits)
        rows = []
        for item in credits:
            at = self.clock(item['at'])
            end = self.clock(item['at'] + item['duration_frames'])
            rows.append(
                '<li><strong>{}</strong> — used {}–{}<br>'
                '<a href="{}" rel="noopener noreferrer">Pexels source page</a> · '
                '<a href="{}" rel="noopener noreferrer">{}</a> · '
                '<a href="{}" rel="noopener noreferrer">License</a></li>'.format(
                    html.escape(item['creator']), at, end, html.escape(item['page_url'], quote=True),
                    html.escape(item['creator_url'], quote=True), html.escape(item['creator']),
                    html.escape(item['license_url'], quote=True)))
        body = '\n'.join(rows) if rows else '<li>No stock media used.</li>'
        page = ('<!doctype html><html lang="en"><meta charset="utf-8"><title>Sources</title>'
                '<meta name="viewport" content="width=device-width, initial-scale=1">'
                '<style>body{font:16px/1.6 system-ui;max-width:760px;margin:2rem auto;padding:0 1rem}'
                'li{padding:1rem 0;border-bottom:1px solid #bbb}a{color:#176775}</style>'
                '<h1>Sources and credits</h1><ul>' + body + '</ul></html>')
        (self.output / 'sources.html').write_text(page, encoding='utf-8')

    @staticmethod
    def clock(frames):
        seconds, frame = divmod(frames, FPS)
        minutes, seconds = divmod(seconds, 60)
        hours, minutes = divmod(minutes, 60)
        return f'{hours:02}:{minutes:02}:{seconds:02}.{round(frame * 1000 / FPS):03}'

    def _new_job(self, kind):
        with self.lock:
            if self.active_job:
                active = self.jobs[self.active_job]
                if active['running']:
                    raise ValueError('Another review job is still running.')
            job_id = uuid4().hex
            job = {'id': job_id, 'kind': kind, 'status': 'running', 'phase': 'Starting',
                   'progress': 1, 'running': True, 'error': None, 'candidates': [],
                   'cancel': Event(), 'provider': None, 'process': None}
            self.jobs[job_id] = job
            self.active_job = job_id
            return job

    def _update_job(self, job, *, phase=None, progress=None):
        with self.lock:
            if phase is not None:
                job['phase'] = phase
            if progress is not None:
                job['progress'] = max(0, min(100, int(progress)))

    def _finish_job(self, job, status, error=None):
        with self.lock:
            job['status'] = status
            job['running'] = False
            job['error'] = error
            job['progress'] = 100 if status == 'completed' else job['progress']
            job['phase'] = {'completed': 'Complete', 'cancelled': 'Canceled', 'failed': 'Needs review'}[status]
            if self.active_job == job['id']:
                self.active_job = None

    def _public_job(self, job):
        with self.lock:
            return {key: deepcopy(job[key]) for key in
                    ('id', 'kind', 'status', 'phase', 'progress', 'running', 'error', 'candidates')}

    def start_dashboard(self, kind, payload):
        with self.lock:
            if type(payload.get('revision')) is not int or payload['revision'] != self.revision:
                raise ValueError('The timeline changed. Refresh before editing.')
            if not self.latest_preview:
                raise ValueError('Wait for the initial preview to finish.')
            job = self._new_job(kind)
        Thread(target=self._dashboard_worker, args=(job, payload), daemon=True).start()
        return job['id']

    def _dashboard_worker(self, job, payload):
        from .model_planning import OllamaClient
        from .search import search

        pending = self.stock_dir / f'edit-{job["id"]}.json'
        try:
            kind = job['kind']
            if kind == 'sample':
                from .motion import sample
                op = payload.get('operation')
                if not isinstance(op, dict) or op.get('action') != 'motion_add':
                    raise ValueError('Choose a motion preset.')
                plan, _ = dashboard.revise(self.plan, op)
                effect = next(e for e in plan['motion_effects'] if e['at'] == op['at'])
                self._update_job(job, phase='Previewing ' + effect['name'], progress=30)
                sample(self.latest_preview, effect, plan, self.stock_dir / f"{job['id']}.webp")
                job['candidates'] = [dict(url='/api/motion-preview/' + job['id'])]
            elif kind == 'find':
                query = payload.get('query')
                if not isinstance(query, str):
                    raise ValueError('Enter a search phrase.')
                self._update_job(job, phase='Searching local scenes', progress=20)
                results = search(self.plan, query, OllamaClient())
                ids = {s['path']: s['id'] for s in self.plan['sources'] if s['role'] == 'raw'}
                job['candidates'] = [dict(source_id=ids[row['path']], seconds=row['seconds'],
                                          action=row['action'], score=row['score']) for row in results]
            elif kind == 'chat':
                self._update_job(job, phase='Drafting an edit with local Qwen', progress=15)
                selected = payload.get('clip')
                if type(selected) is not int or not 1 <= selected <= len(self.plan['timeline']):
                    raise ValueError('Select a clip.')
                op = dashboard.propose(self.plan, payload.get('message'), selected, OllamaClient())
                _, summary = dashboard.revise(self.plan, op)
                job['candidates'] = [dict(operation=op, summary=summary)]
            else:
                self._update_job(job, phase='Checking timeline', progress=10)
                if kind == 'restore':
                    number = payload.get('number')
                    if type(number) is not int or not 1 <= number < self.revision:
                        raise ValueError('Select a previous revision.')
                    plan = json.loads((self.output / 'revisions' / f'{number:03d}' / 'edit-plan.json').read_text())
                    if plan.get('stock_credits') != self.plan.get('stock_credits'):
                        raise ValueError('Stock assets differ. This revision is available for comparison only.')
                    validate(plan, self.plan['sources'])
                    summary = f'Restore revision {number}'
                else:
                    plan, summary = dashboard.revise(self.plan, payload.get('operation'))
                write_json(pending, plan)
                if job['cancel'].is_set():
                    raise JobCancelled()
                path = self._render_revision(job, pending)
                self._commit_plan(plan, path)
                job['candidates'] = [dict(summary=summary)]
            if kind in ('chat', 'find', 'sample') and job['cancel'].is_set():
                raise JobCancelled()
            self._finish_job(job, 'completed')
        except JobCancelled:
            self._finish_job(job, 'cancelled')
        except (ValueError, OSError, RuntimeError, KeyError, TypeError, IndexError) as error:
            self._finish_job(job, 'failed', str(error))
        finally:
            pending.unlink(missing_ok=True)

    def start_search(self, payload):
        if payload.get('enabled') is not True:
            raise ValueError('Enable Find stock media before searching.')
        query = generic_query(payload.get('query'))
        at, length = payload.get('at_frame'), payload.get('duration_frames')
        if type(at) is not int or type(length) is not int or at < 0 or length <= 0:
            raise ValueError('Choose a valid integer start frame and B-roll duration.')
        if at + length > self.plan['duration_frames'] or length > 30 * 60:
            raise ValueError('B-roll placement must fit within the edit and be no longer than 60 seconds.')
        job = self._new_job('search')
        job['placement'] = {'at_frame': at, 'duration_frames': length}
        Thread(target=self._search_worker, args=(job, query), daemon=True).start()
        return job['id']

    def _search_worker(self, job, query):
        try:
            self._update_job(job, phase='Searching Pexels for the generic phrase only', progress=10)
            provider = self.provider_factory()
            job['provider'] = provider
            shape = orientation(self.plan['width'], self.plan['height'])
            duration = job['placement']['duration_frames'] / FPS
            candidates = provider.search(query, target_orientation=shape, target_duration=duration, limit=3)
            if job['cancel'].is_set():
                raise JobCancelled()
            job['candidates'] = [{key: value for key, value in item.items() if key != 'download_url'}
                                 for item in candidates]
            phase = (f'{len(candidates)} ranked candidates ready' if candidates else
                     'No suitable match; local footage is unchanged. Review the gap.')
            self._update_job(job, phase=phase, progress=100)
            self._finish_job(job, 'completed')
        except JobCancelled:
            destination.unlink(missing_ok=True)
            self._finish_job(job, 'cancelled')
        except (ValueError, OSError, RuntimeError, KeyError, TypeError) as error:
            self._finish_job(job, 'failed', str(error))

    def start_apply(self, payload):
        if self.targeted_passes >= 2:
            raise ValueError('The draft has used its two targeted revision passes.')
        job_id = payload.get('job_id')
        candidate_id = payload.get('candidate_id')
        search_job = self.jobs.get(job_id) if isinstance(job_id, str) else None
        if (not search_job or search_job['kind'] != 'search' or search_job['status'] != 'completed'
                or not any(item['id'] == candidate_id for item in search_job['candidates'])):
            raise ValueError('Choose a candidate from a completed Pexels search.')
        placement = search_job['placement']
        at, length = payload.get('at_frame'), payload.get('duration_frames')
        if (type(at) is not int or type(length) is not int or at < 0 or length <= 0
                or at + length > self.plan['duration_frames'] or length > 30 * 60):
            raise ValueError('B-roll placement must fit within the edit.')
        replace_id = payload.get('replace_id')
        existing_ids = {item['placement_id'] for item in self.plan.get('stock_credits', [])}
        if replace_id is not None and replace_id not in existing_ids:
            raise ValueError('The stock placement selected for replacement no longer exists.')
        if replace_id is None and (at != placement['at_frame'] or length != placement['duration_frames']):
            raise ValueError('Use the timestamp and duration entered for this search.')
        for item in self.plan['timeline']:
            if item['track'] != 'V3' or (replace_id and item.get('placement_id') == replace_id):
                continue
            if at < item['at'] + item['source_out'] - item['source_in'] and item['at'] < at + length:
                raise ValueError('Stock B-roll placements cannot overlap.')
        job = self._new_job('apply')
        job['provider'] = search_job['provider']
        job['candidate_id'] = candidate_id
        job['placement'] = {'at_frame': at, 'duration_frames': length, 'replace_id': replace_id}
        Thread(target=self._apply_worker, args=(job,), daemon=True).start()
        return job['id']

    def _apply_worker(self, job):
        destination = self.stock_dir / f'pexels-{job["candidate_id"]}-{uuid4().hex}.mp4'
        pending_plan = self.stock_dir / f'plan-{job["id"]}.json'
        try:
            self._update_job(job, phase='Downloading selected Pexels asset', progress=12)
            metadata = job['provider'].download_selected(
                job['candidate_id'], destination, cancelled=job['cancel'].is_set)
            if job['cancel'].is_set():
                raise JobCancelled()
            source = inspect(destination, 'stock')
            placement = job['placement']
            length = placement['duration_frames']
            if not source['video'] or frame_count(source['duration']) < length:
                raise ValueError('Selected stock asset is shorter than the requested placement; local footage was kept.')
            plan = deepcopy(self.plan)
            replace_id = placement['replace_id']
            removed_paths = self._remove_placement(plan, replace_id) if replace_id else []
            if any(start < placement['at_frame'] + length and placement['at_frame'] < end
                   for start, end in self._stock_intervals(plan)):
                raise ValueError('Stock B-roll placements cannot overlap.')
            plan['sources'].append(source)
            stock_entry = {
                'source_id': source['id'], 'source_in': 0, 'source_out': length,
                'at': placement['at_frame'], 'track': 'V3', 'operation': 'stock_broll',
                'purpose': f'Pexels B-roll: {metadata["query"]}',
                'placement_id': uuid4().hex,
            }
            plan['timeline'].append(stock_entry)
            plan.setdefault('stock_credits', []).append({
                'placement_id': stock_entry['placement_id'], 'source_id': source['id'],
                'query': metadata['query'], 'page_url': metadata['page_url'],
                'creator': metadata['creator'], 'creator_url': metadata['creator_url'],
                'license_url': metadata['license_url'], 'at': placement['at_frame'],
                'duration_frames': length,
            })
            validate(plan, plan['sources'])
            write_json(pending_plan, plan)
            self._update_job(job, phase='Rendering and checking the local revision', progress=25)
            revision_path = self._render_revision(job, pending_plan)
            self._commit_plan(plan, revision_path, targeted=True)
            self._remove_managed_assets(removed_paths)
            self._finish_job(job, 'completed')
        except JobCancelled:
            self._finish_job(job, 'cancelled')
        except (ValueError, OSError, RuntimeError, KeyError, TypeError) as error:
            destination.unlink(missing_ok=True)
            self._finish_job(job, 'failed', str(error))
        finally:
            pending_plan.unlink(missing_ok=True)

    def start_remove(self, payload):
        if self.targeted_passes >= 2:
            raise ValueError('The draft has used its two targeted revision passes.')
        placement_id = payload.get('placement_id')
        if not isinstance(placement_id, str) or not any(
                item['placement_id'] == placement_id for item in self.plan.get('stock_credits', [])):
            raise ValueError('Stock placement not found.')
        job = self._new_job('remove')
        job['placement_id'] = placement_id
        Thread(target=self._remove_worker, args=(job,), daemon=True).start()
        return job['id']

    def _remove_worker(self, job):
        pending_plan = self.stock_dir / f'plan-{job["id"]}.json'
        try:
            plan = deepcopy(self.plan)
            removed_paths = self._remove_placement(plan, job['placement_id'])
            validate(plan, plan['sources'])
            write_json(pending_plan, plan)
            self._update_job(job, phase='Rendering revision without the selected stock clip', progress=20)
            revision_path = self._render_revision(job, pending_plan)
            self._commit_plan(plan, revision_path, targeted=True)
            self._remove_managed_assets(removed_paths)
            self._finish_job(job, 'completed')
        except JobCancelled:
            self._finish_job(job, 'cancelled')
        except (ValueError, OSError, RuntimeError, KeyError, TypeError) as error:
            self._finish_job(job, 'failed', str(error))
        finally:
            pending_plan.unlink(missing_ok=True)

    @staticmethod
    def _remove_placement(plan, placement_id):
        entry = next((item for item in plan['timeline']
                      if item.get('placement_id') == placement_id and item.get('operation') == 'stock_broll'), None)
        if entry is None:
            raise ValueError('Stock placement not found.')
        source_id = entry['source_id']
        plan['timeline'].remove(entry)
        plan['stock_credits'] = [item for item in plan.get('stock_credits', [])
                                 if item['placement_id'] != placement_id]
        if not any(item['source_id'] == source_id for item in plan['timeline']):
            source = next(item for item in plan['sources'] if item['id'] == source_id)
            plan['sources'].remove(source)
            return [Path(source['path'])]
        return []

    @staticmethod
    def _stock_intervals(plan):
        return [(item['at'], item['at'] + item['source_out'] - item['source_in'])
                for item in plan['timeline'] if item.get('track') == 'V3']

    def _render_revision(self, job, plan_path):
        next_revision = self.revision + 1
        revision_path = self.output / 'revisions' / f'{next_revision:03d}'
        revision_path.parent.mkdir(exist_ok=True)
        progress_path = self.progress_dir / f'{job["id"]}.json'
        log = TemporaryFile()
        command = [
            str(ROOT / 'vlog'), '--cache', str(self.cache), 'render',
            '--plan', str(plan_path), '--out', str(revision_path), '--progress-file', str(progress_path),
        ]
        if not filmcraft.locate():
            command.append('--no-editor')
        process = self.process_factory(
            command, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
        job['process'] = process
        try:
            while process.poll() is None:
                if job['cancel'].wait(0.2):
                    self._update_job(job, phase='Canceling render', progress=job.get('progress', 35))
                    try:
                        os.killpg(process.pid, signal.SIGTERM)
                    except ProcessLookupError:
                        pass
                    try:
                        process.wait(timeout=3)
                    except subprocess.TimeoutExpired:
                        try:
                            os.killpg(process.pid, signal.SIGKILL)
                        except ProcessLookupError:
                            pass
                        process.wait()
                    raise JobCancelled()
                try:
                    state = json.loads(progress_path.read_text(encoding='utf-8'))
                    self._update_job(job, phase=state['phase'], progress=state['progress'])
                except (OSError, ValueError, KeyError, TypeError):
                    self._update_job(job, phase='Rendering locally', progress=35)
            if job['cancel'].is_set():
                raise JobCancelled()
            if process.returncode:
                log.seek(max(0, log.tell() - 6000))
                detail = log.read().decode(errors='replace').strip()
                raise RuntimeError(f'Local render failed: {detail[-3000:]}')
            if not (revision_path / 'preview.mp4').is_file():
                raise RuntimeError('Local render completed without a preview file.')
            return revision_path
        except (OSError, RuntimeError, JobCancelled):
            if process.poll() is None:
                try:
                    os.killpg(process.pid, signal.SIGTERM)
                except ProcessLookupError:
                    pass
                process.wait()
            if revision_path.exists():
                shutil.rmtree(revision_path)
            raise
        finally:
            progress_path.unlink(missing_ok=True)
            log.close()

    def _commit_plan(self, plan, revision_path, *, targeted=False):
        write_json(self.current_plan_path, plan)
        report = revision_path / 'review.md'
        flags, audio_diagnostics = [], []
        if report.is_file():
            diagnostics = []
            for line in report.read_text(encoding='utf-8').splitlines():
                if not line.startswith('- '):
                    continue
                match = re.search(
                    r'(black_start|freeze_start|freeze_end|silence_start|silence_end|'
                    r'mean_volume|max_volume):\s*(.*)$', line[2:])
                if match:
                    diagnostics.append(f'{match.group(1)}: {match.group(2).strip()}')
            flags = [line for line in diagnostics
                     if line.startswith(('black_start:', 'freeze_start:', 'silence_start:'))]
            audio_diagnostics = [line for line in diagnostics
                                 if line.startswith(('silence_start:', 'silence_end:',
                                                     'mean_volume:', 'max_volume:'))]
        with self.lock:
            self.plan = plan
            self.revision += 1
            if targeted:
                self.targeted_passes += 1
            self.latest_preview = revision_path / 'preview.mp4'
            project = revision_path / 'timeline.fcproj'
            self.latest_project = project if project.is_file() else None
            self.quality_flags = flags
            self.audio_diagnostics = audio_diagnostics
        self._write_sources()

    def _remove_managed_assets(self, paths):
        for path in paths:
            resolved = path.resolve()
            if resolved.parent == self.stock_dir.resolve():
                resolved.unlink(missing_ok=True)

    def cancel(self, job_id):
        job = self.jobs.get(job_id)
        if not job or not job['running']:
            raise ValueError('There is no running job with that ID.')
        job['cancel'].set()
        return self._public_job(job)

    def get_job(self, job_id):
        job = self.jobs.get(job_id)
        if not job:
            raise ValueError('Job not found.')
        public = self._public_job(job)
        if job['kind'] == 'search':
            public['candidates'] = deepcopy(job['candidates'])
        return public

    def state(self):
        with self.lock:
            desk = dashboard.snapshot(self.plan)
            credits = deepcopy(self.plan.get('stock_credits', []))
            duration_frames = self.plan['duration_frames']
            suggestions = deepcopy(self.plan.get('stock_suggestions', []))
            sound_suggestions = deepcopy(self.plan.get('sound_cue_suggestions', []))
            revision = self.revision
            preview = self.latest_preview is not None and self.latest_preview.is_file()
            frames = (sorted(path.name for path in
                             (self.latest_preview.parent / 'review-frames').glob('*.jpg'))
                      if preview else [])
            quality_flags = list(self.quality_flags)
            audio_diagnostics = list(self.audio_diagnostics)
            latest = self.jobs.get(self.active_job) if self.active_job else None
            latest_public = self._public_job(latest) if latest else None
        placements = []
        for item in credits:
            placements.append({
                **item,
                'at_seconds': round(item['at'] / FPS, 3),
                'duration_seconds': round(item['duration_frames'] / FPS, 3),
                'at_time': self.clock(item['at']),
                'end_time': self.clock(item['at'] + item['duration_frames']),
            })
        return {**desk, 'duration_frames': duration_frames, 'fps': FPS,
                'stock_suggestions': suggestions,
                'sound_cue_suggestions': sound_suggestions,
                'placements': placements, 'revision': revision,
                'preview_url': '/api/preview' if preview else None,
                'frames': [{'frame': int(name[:6]), 'url': f'/api/frames/{name}'}
                           for name in frames],
                'project_url': '/api/project' if self.latest_project else None,
                'targeted_passes_remaining': max(0, 2 - self.targeted_passes),
                'review_status': 'Needs review' if quality_flags else 'Technical checks passed',
                'quality_flags': quality_flags,
                'audio_diagnostics': audio_diagnostics,
                'latest_job': latest_public}

    def start_initial_render(self):
        job = self._new_job('render')
        Thread(target=self._initial_render_worker, args=(job,), daemon=True).start()
        return job['id']

    def _initial_render_worker(self, job):
        try:
            self._update_job(job, phase='Rendering the local edit', progress=5)
            revision_path = self._render_revision(job, self.current_plan_path)
            self._commit_plan(self.plan, revision_path)
            self._finish_job(job, 'completed')
        except JobCancelled:
            self._finish_job(job, 'cancelled')
        except (ValueError, OSError, RuntimeError, KeyError, TypeError) as error:
            self._finish_job(job, 'failed', str(error))

    def serve_file(self, handler, path, *, token_required=False, content_type='video/mp4'):
        if token_required:
            query = parse_qs(urlsplit(handler.path).query)
            supplied = query.get('token', [''])[0]
            if not _safe_equal(supplied, self.token):
                handler.send_error(403)
                return
        try:
            size = path.stat().st_size
            start, end, status = 0, size - 1, 200
            range_header = handler.headers.get('Range')
            if range_header:
                match = re.fullmatch(r'bytes=(\d*)-(\d*)', range_header.strip())
                if not match:
                    handler.send_error(416)
                    return
                first, last = match.groups()
                if first:
                    start = int(first)
                    end = min(size - 1, int(last)) if last else size - 1
                elif last:
                    start = max(0, size - int(last))
                if start > end or start >= size:
                    handler.send_response(416)
                    handler.send_header('Content-Range', f'bytes */{size}')
                    handler.end_headers()
                    return
                status = 206
            handler.send_response(status)
            handler.send_header('Content-Type', content_type)
            handler.send_header('Accept-Ranges', 'bytes')
            handler.send_header('Content-Length', str(end - start + 1))
            handler.send_header('Cache-Control', 'no-store')
            if status == 206:
                handler.send_header('Content-Range', f'bytes {start}-{end}/{size}')
            handler.end_headers()
            with path.open('rb') as stream:
                stream.seek(start)
                remaining = end - start + 1
                while remaining:
                    chunk = stream.read(min(64 * 1024, remaining))
                    if not chunk:
                        break
                    handler.wfile.write(chunk)
                    remaining -= len(chunk)
        except OSError:
            handler.send_error(404)


def _safe_equal(left, right):
    import hmac
    return hmac.compare_digest(str(left), str(right))


def handler_for(workspace):
    class Handler(BaseHTTPRequestHandler):
        server_version = 'VlogReview/1'

        def log_message(self, format_string, *args):
            return

        def _local_origin(self):
            try:
                if not ipaddress.ip_address(self.client_address[0]).is_loopback:
                    return False
                host = self.headers.get('Host', '')
                parsed_host = urlsplit(f'http://{host}').hostname
                if parsed_host not in ('127.0.0.1', 'localhost'):
                    return False
                origin = self.headers.get('Origin')
                return origin is None or origin == f'http://{host}'
            except ValueError:
                return False

        def _authorized(self, *, query_token=False):
            if not self._local_origin():
                return False
            supplied = self.headers.get('X-Vlog-Token', '')
            if query_token:
                supplied = parse_qs(urlsplit(self.path).query).get('token', [''])[0]
            return _safe_equal(supplied, workspace.token)

        def _json(self, status, payload):
            data = json.dumps(payload, ensure_ascii=False).encode('utf-8')
            self.send_response(status)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.send_header('Content-Length', str(len(data)))
            self.send_header('Cache-Control', 'no-store')
            self.end_headers()
            self.wfile.write(data)

        def _body(self):
            if self.headers.get_content_type() != 'application/json':
                raise ValueError('Requests must use application/json.')
            length = int(self.headers.get('Content-Length', '0'))
            if not 0 < length <= MAX_REQUEST_BYTES:
                raise ValueError('Request body is empty or too large.')
            payload = json.loads(self.rfile.read(length))
            if not isinstance(payload, dict):
                raise ValueError('Request body must be a JSON object.')
            return payload

        def do_GET(self):
            if not self._local_origin():
                self.send_error(403)
                return
            path = urlsplit(self.path).path
            if path == '/':
                template = (Path(__file__).with_name('review.html')).read_text(encoding='utf-8')
                body = template.replace('__TOKEN__', json.dumps(workspace.token)).encode('utf-8')
                self.send_response(200)
                self.send_header('Content-Type', 'text/html; charset=utf-8')
                self.send_header('Content-Length', str(len(body)))
                self.send_header('Cache-Control', 'no-store')
                self.end_headers()
                self.wfile.write(body)
            elif path == '/api/state' and self._authorized():
                self._json(200, workspace.state())
            elif path == '/api/state':
                self.send_error(403)
            elif path.startswith('/api/jobs/') and self._authorized():
                try:
                    self._json(200, workspace.get_job(unquote(path.rsplit('/', 1)[-1])))
                except ValueError as error:
                    self._json(404, {'error': str(error)})
            elif path.startswith('/api/jobs/'):
                self.send_error(403)
            elif path.startswith('/api/motion-preview/'):
                if not self._authorized(query_token=True):
                    self.send_error(403)
                    return
                key = path.rsplit('/',1)[-1]
                job = workspace.jobs.get(key)
                if not job or job['kind'] != 'sample' or job['status'] != 'completed':
                    self.send_error(404)
                    return
                workspace.serve_file(self, workspace.stock_dir / f'{key}.webp',
                                     token_required=True, content_type='image/webp')
            elif path.startswith('/api/revisions/'):
                if not self._authorized(query_token=True):
                    self.send_error(403)
                    return
                number = path.rsplit('/', 1)[-1]
                if not re.fullmatch(r'[0-9]{1,6}', number) or not 1 <= int(number) <= workspace.revision:
                    self.send_error(404)
                    return
                preview = workspace.output / 'revisions' / f'{int(number):03d}' / 'preview.mp4'
                workspace.serve_file(self, preview, token_required=True)
            elif path == '/api/preview' and self._authorized(query_token=True):
                preview = workspace.latest_preview
                if preview:
                    workspace.serve_file(self, preview, token_required=True)
                else:
                    self.send_error(404)
            elif path == '/api/preview':
                self.send_error(403)
            elif path.startswith('/api/frames/') and self._authorized(query_token=True):
                name = unquote(path.rsplit('/', 1)[-1])
                if not re.fullmatch(r'\d{6}\.jpg', name) or not workspace.latest_preview:
                    self.send_error(404)
                    return
                frame = workspace.latest_preview.parent / 'review-frames' / name
                workspace.serve_file(self, frame, token_required=True, content_type='image/jpeg')
            elif path.startswith('/api/frames/'):
                self.send_error(403)
            elif path == '/api/project' and self._authorized(query_token=True):
                project = workspace.latest_project
                if project and project.is_file():
                    data = project.read_bytes()
                    self.send_response(200)
                    self.send_header('Content-Type', 'application/octet-stream')
                    self.send_header('Content-Disposition', 'attachment; filename="timeline.fcproj"')
                    self.send_header('Content-Length', str(len(data)))
                    self.send_header('Cache-Control', 'no-store')
                    self.end_headers()
                    self.wfile.write(data)
                else:
                    self.send_error(404)
            elif path == '/api/project':
                self.send_error(403)
            elif path == '/sources':
                data = (workspace.output / 'sources.html').read_bytes()
                self.send_response(200)
                self.send_header('Content-Type', 'text/html; charset=utf-8')
                self.send_header('Content-Length', str(len(data)))
                self.send_header('Cache-Control', 'no-store')
                self.end_headers()
                self.wfile.write(data)
            else:
                self.send_error(404)

        def do_POST(self):
            if not self._authorized():
                self.send_error(403)
                return
            try:
                payload = self._body()
                path = urlsplit(self.path).path
                if path in ('/api/chat', '/api/find', '/api/edit', '/api/restore', '/api/sample'):
                    job_id = workspace.start_dashboard(path[5:], payload)
                elif path == '/api/search':
                    job_id = workspace.start_search(payload)
                elif path == '/api/apply':
                    job_id = workspace.start_apply(payload)
                elif path == '/api/remove':
                    job_id = workspace.start_remove(payload)
                elif path == '/api/cancel':
                    job = workspace.cancel(payload.get('job_id'))
                    self._json(200, job)
                    return
                else:
                    self._json(404, {'error': 'Unknown endpoint.'})
                    return
                self._json(202, {'job_id': job_id})
            except (ValueError, OSError, RuntimeError, KeyError, TypeError) as error:
                self._json(400, {'error': str(error)})

    return Handler


def serve(plan_path, output, cache, host='127.0.0.1', port=8765):
    if host != '127.0.0.1':
        raise ValueError('The review UI can bind only to 127.0.0.1.')
    workspace = ReviewWorkspace(plan_path, output, cache)
    server = ThreadingHTTPServer((host, port), handler_for(workspace))
    server.daemon_threads = True
    workspace.start_initial_render()
    url = f'http://127.0.0.1:{server.server_address[1]}/'
    print(f'Local review UI: {url}', flush=True)
    print(f'Workspace: {workspace.output}', flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.shutdown()
        server.server_close()
        for job in list(workspace.jobs.values()):
            if job['running']:
                job['cancel'].set()
                process = job.get('process')
                if process and process.poll() is None:
                    try:
                        os.killpg(process.pid, signal.SIGTERM)
                    except ProcessLookupError:
                        pass
