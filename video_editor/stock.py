"""Opt-in Pexels video search and selected-asset download."""

from contextlib import closing
from math import exp, isfinite
import json
import os
from pathlib import Path
import re
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

API_ROOT = 'https://api.pexels.com/v1/videos'
PEXELS_LICENSE = 'https://www.pexels.com/license/'
API_HOST = 'api.pexels.com'
FILE_HOSTS = {'player.vimeo.com', 'videos.pexels.com'}
IMAGE_HOSTS = {'images.pexels.com'}
MAX_ASSET_BYTES = 500 * 1024 * 1024


class StockProviderError(RuntimeError):
    """A safe, user-facing stock-provider failure."""


class _PexelsRedirects(HTTPRedirectHandler):
    def redirect_request(self, request, response, code, message, headers, new_url):
        try:
            target = urlsplit(new_url)
            origin = urlsplit(request.full_url)
            port = target.port
        except (TypeError, ValueError):
            return None
        allowed = {API_HOST} if origin.hostname == API_HOST else FILE_HOSTS
        if (target.scheme != 'https' or target.hostname not in allowed
                or port not in (None, 443) or target.username is not None or target.password is not None):
            return None
        return super().redirect_request(request, response, code, message, headers, new_url)


def generic_query(value):
    if not isinstance(value, str):
        raise ValueError('Stock search requires a short, generic phrase.')
    if re.search(r'[/\\]|://|@|[A-Za-z0-9_-]+\.[A-Za-z0-9]{2,5}$', value.strip()):
        raise ValueError('Stock search accepts a generic scene phrase, not paths, URLs, or filenames.')
    terms = re.findall(r'[A-Za-z0-9]+(?:[-\'][A-Za-z0-9]+)?', value)
    phrase = ' '.join(terms)
    if not phrase or len(phrase) > 80 or len(terms) > 8:
        raise ValueError('Use a generic stock-search phrase of at most 8 words and 80 characters.')
    return phrase


def orientation(width, height):
    ratio = width / height
    return 'portrait' if ratio < 0.85 else 'landscape' if ratio > 1.15 else 'square'


def safe_https_url(value, hosts, path_prefix=None):
    try:
        parts = urlsplit(value)
        port = parts.port
    except (TypeError, ValueError):
        return False
    return (parts.scheme == 'https' and parts.hostname in hosts and parts.username is None
            and parts.password is None and port in (None, 443)
            and (path_prefix is None or parts.path.startswith(path_prefix)))


class PexelsProvider:
    def __init__(self, api_key=None, opener=None):
        self._api_key = api_key if api_key is not None else os.environ.get('PEXELS_API_KEY')
        self._opener = opener or build_opener(ProxyHandler({}), _PexelsRedirects()).open
        self._selected_candidates = {}

    def _open(self, request, timeout):
        try:
            return self._opener(request, timeout=timeout)
        except HTTPError as error:
            if error.code == 429:
                raise StockProviderError('Pexels API rate limit reached; keep the local footage and review the gap.') from None
            if error.code in (401, 403):
                raise StockProviderError('Pexels API authorization failed; check the local PEXELS_API_KEY.') from None
            raise StockProviderError(f'Pexels API request failed with HTTP {error.code}.') from None
        except (URLError, TimeoutError, OSError):
            raise StockProviderError('Pexels API is unavailable; keep the local footage and review the gap.') from None

    @staticmethod
    def _file(video):
        files = video.get('video_files')
        if not isinstance(files, list):
            return None
        valid = [item for item in files if isinstance(item, dict)
                 and item.get('file_type') == 'video/mp4'
                 and isinstance(item.get('width'), int) and isinstance(item.get('height'), int)
                 and item['width'] > 0 and item['height'] > 0
                 and safe_https_url(item.get('link'), FILE_HOSTS)]
        if not valid:
            return None
        return max(valid, key=lambda item: (item['width'] * item['height'], item.get('fps', 0)))

    @staticmethod
    def _score(video, phrase, target_orientation, target_duration, rank):
        terms = set(re.findall(r'[a-z0-9]+', phrase.lower()))
        tags = video.get('tags', [])
        labels = []
        if isinstance(tags, list):
            labels.extend(tag if isinstance(tag, str) else tag.get('title', '')
                          for tag in tags if isinstance(tag, (str, dict)))
        tag_terms = set(re.findall(r'[a-z0-9]+', ' '.join(labels).lower()))
        relevance = len(terms & tag_terms) / max(1, len(terms)) if tag_terms else 1 / (rank + 1)
        shape = orientation(video['width'], video['height'])
        orientation_score = (1.0 if shape == target_orientation else
                             0.55 if shape == 'square' else 0.0) if target_orientation else 0.5
        duration = video['duration']
        duration_score = (exp(-abs(duration - target_duration) / max(target_duration, 2))
                          if target_duration else 1.0)
        return round(0.55 * relevance + 0.25 * orientation_score + 0.20 * duration_score, 5), shape

    def search(self, phrase, *, target_orientation=None, target_duration=None, limit=3):
        phrase = generic_query(phrase)
        if not self._api_key:
            raise StockProviderError('Find stock media is enabled, but PEXELS_API_KEY is not configured locally.')
        if target_orientation not in (None, 'portrait', 'landscape', 'square'):
            raise ValueError('Target orientation must be portrait, landscape, square, or omitted.')
        if target_duration is not None and (not isfinite(target_duration) or target_duration <= 0):
            raise ValueError('Target B-roll duration must be positive and finite.')
        if type(limit) is not int or not 1 <= limit <= 5:
            raise ValueError('Candidate limit must be between 1 and 5.')
        params = {'query': phrase, 'per_page': min(10, max(5, limit * 2))}
        if target_orientation:
            params['orientation'] = target_orientation
        request = Request(
            f'{API_ROOT}/search?{urlencode(params)}',
            headers={'Authorization': self._api_key, 'Accept': 'application/json'},
        )
        with closing(self._open(request, timeout=15)) as response:
            if not safe_https_url(response.geturl(), {API_HOST}, '/v1/videos/search'):
                raise StockProviderError('Pexels redirected the search to an unsupported host.')
            payload = json.loads(response.read(5_000_001))
        videos = payload.get('videos') if isinstance(payload, dict) else None
        if not isinstance(videos, list):
            raise StockProviderError('Pexels returned an invalid video-search response.')

        candidates = []
        for rank, video in enumerate(videos):
            if not isinstance(video, dict):
                continue
            video_id = video.get('id')
            width, height, duration = video.get('width'), video.get('height'), video.get('duration')
            user = video.get('user')
            if (type(video_id) is not int or video_id <= 0 or type(width) is not int or width <= 0
                    or type(height) is not int or height <= 0 or type(duration) not in (int, float)
                    or not isfinite(duration) or duration <= 0 or not isinstance(user, dict)):
                continue
            page = video.get('url')
            creator_url = user.get('url')
            creator = user.get('name')
            thumbnail = video.get('image')
            media_file = self._file(video)
            if (not media_file or not isinstance(creator, str) or not creator.strip()
                    or not safe_https_url(page, {'www.pexels.com'}, '/video/')
                    or not safe_https_url(creator_url, {'www.pexels.com'}, '/@')
                    or not safe_https_url(thumbnail, IMAGE_HOSTS, '/photos/')):
                continue
            score, shape = self._score(video, phrase, target_orientation, target_duration, rank)
            candidates.append({
                'id': video_id,
                'page_url': page,
                'creator': creator.strip(),
                'creator_url': creator_url,
                'thumbnail_url': thumbnail,
                'license_url': PEXELS_LICENSE,
                'duration': float(duration),
                'width': width,
                'height': height,
                'orientation': shape,
                'score': score,
                'download_url': media_file['link'],
                'file_width': media_file['width'],
                'file_height': media_file['height'],
                'query': phrase,
            })
        candidates.sort(key=lambda item: (item['score'], item['file_width'] * item['file_height']), reverse=True)
        self._selected_candidates = {item['id']: item for item in candidates}
        return candidates[:limit]

    def download_selected(self, candidate_id, destination, *, cancelled=None):
        candidate = self._selected_candidates.get(candidate_id)
        if candidate is None:
            raise StockProviderError('Select a candidate from the current Pexels search before downloading.')
        url = candidate['download_url']
        if not safe_https_url(url, FILE_HOSTS):
            raise StockProviderError('Pexels returned an unsupported media host; nothing was downloaded.')
        destination = Path(destination)
        if destination.exists():
            raise FileExistsError(f'Selected stock output already exists: {destination}')
        destination.parent.mkdir(parents=True, exist_ok=True)
        partial = destination.with_name(destination.name + '.part')
        request = Request(url, headers={'Accept': 'video/mp4'})
        try:
            with closing(self._open(request, timeout=30)) as response, partial.open('xb') as output:
                if not safe_https_url(response.geturl(), FILE_HOSTS):
                    raise StockProviderError('Pexels redirected the download to an unsupported host.')
                content_length = response.headers.get('Content-Length')
                if content_length and int(content_length) > MAX_ASSET_BYTES:
                    raise StockProviderError('Selected stock asset exceeds the 500 MB download limit.')
                received = 0
                while True:
                    if cancelled and cancelled():
                        raise StockProviderError('Stock download canceled.')
                    chunk = response.read(1024 * 1024)
                    if not chunk:
                        break
                    received += len(chunk)
                    if received > MAX_ASSET_BYTES:
                        raise StockProviderError('Selected stock asset exceeds the 500 MB download limit.')
                    output.write(chunk)
            if received == 0:
                raise StockProviderError('Selected Pexels video download was empty.')
            partial.replace(destination)
        finally:
            partial.unlink(missing_ok=True)
        return {
            key: value for key, value in candidate.items()
            if key != 'download_url'
        }
