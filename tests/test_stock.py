import io
import json
import tempfile
import unittest
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from video_editor.stock import PexelsProvider, StockProviderError


class FakeResponse(io.BytesIO):
    def __init__(self, value, url=''):
        super().__init__(value)
        self.headers = {'Content-Length': str(len(value))}
        self._url = url

    def geturl(self):
        return self._url


def video(video_id, *, width, height, duration, tags, creator='Creator'):
    return {
        'id': video_id,
        'width': width,
        'height': height,
        'duration': duration,
        'url': f'https://www.pexels.com/video/{video_id}/',
        'image': f'https://images.pexels.com/photos/{video_id}/preview.jpeg',
        'user': {'name': creator, 'url': 'https://www.pexels.com/@creator'},
        'tags': tags,
        'video_files': [{
            'file_type': 'video/mp4',
            'width': width,
            'height': height,
            'fps': 30,
            'link': f'https://player.vimeo.com/external/{video_id}.hd.mp4?token=sample',
        }],
    }


class StockProviderTests(unittest.TestCase):
    def test_search_is_generic_ranked_and_does_not_send_other_context(self):
        payload = json.dumps({'videos': [
            video(10, width=1920, height=1080, duration=12, tags=['landscape', 'city']),
            video(11, width=1080, height=1920, duration=4, tags=['person working at a laptop']),
            video(12, width=1280, height=720, duration=4, tags=['person working']),
        ]}).encode()
        requests = []

        def opener(request, timeout):
            requests.append(request)
            return FakeResponse(payload, request.full_url)

        provider = PexelsProvider('test-secret', opener)
        candidates = provider.search('person working at laptop', target_orientation='portrait',
                                     target_duration=4, limit=3)
        self.assertEqual(candidates[0]['id'], 11)
        self.assertEqual(len(candidates), 3)
        self.assertEqual(requests[0].get_header('Authorization'), 'test-secret')
        parsed = urlsplit(requests[0].full_url)
        self.assertEqual(parsed.netloc, 'api.pexels.com')
        self.assertEqual(parse_qs(parsed.query), {
            'query': ['person working at laptop'], 'per_page': ['6'], 'orientation': ['portrait'],
        })
        self.assertEqual(candidates[0]['license_url'], 'https://www.pexels.com/license/')

    def test_only_selected_candidate_is_downloaded_without_api_key_header(self):
        payload = json.dumps({'videos': [
            video(21, width=1080, height=1920, duration=3, tags=['city street']),
            video(22, width=1080, height=1920, duration=4, tags=['city street']),
        ]}).encode()
        requests = []

        def opener(request, timeout):
            requests.append(request)
            return FakeResponse(payload if len(requests) == 1 else b'one selected video',
                                request.full_url)

        provider = PexelsProvider('local-secret', opener)
        candidates = provider.search('city street', target_orientation='portrait', target_duration=4)
        with tempfile.TemporaryDirectory() as temporary:
            target = Path(temporary) / 'selected.mp4'
            metadata = provider.download_selected(candidates[0]['id'], target)
            self.assertEqual(target.read_bytes(), b'one selected video')
            self.assertEqual(metadata['id'], candidates[0]['id'])
            self.assertNotIn('Authorization', requests[1].header_items())
            self.assertEqual(len(requests), 2)
            with self.assertRaises(StockProviderError):
                provider.download_selected(999, Path(temporary) / 'not-selected.mp4')
            self.assertEqual(len(requests), 2)

    def test_missing_key_and_private_or_overlong_query_fail_before_request(self):
        def forbidden_opener(*args, **kwargs):
            self.fail('Provider must not make a request for invalid or unauthorized searches.')

        with self.assertRaisesRegex(StockProviderError, 'PEXELS_API_KEY'):
            PexelsProvider('', forbidden_opener).search('person at a desk')
        provider = PexelsProvider('test-secret', forbidden_opener)
        for phrase in ('private-footage.mp4', '/home/user/clip', 'one two three four five six seven eight nine'):
            with self.subTest(phrase=phrase), self.assertRaises(ValueError):
                provider.search(phrase)

    def test_invalid_provider_file_host_is_never_downloaded(self):
        entry = video(31, width=1080, height=1920, duration=4, tags=['city'])
        entry['video_files'][0]['link'] = 'https://example.com/hidden.mp4'
        provider = PexelsProvider('test-secret', lambda request, timeout: FakeResponse(
            json.dumps({'videos': [entry]}).encode(), request.full_url))
        self.assertEqual(provider.search('city', target_orientation='portrait'), [])
