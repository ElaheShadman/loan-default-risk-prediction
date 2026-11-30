import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import smoke_http


class Response:
    def __init__(self, status, payload, url):
        self.status = status
        self.body = json.dumps(payload).encode()
        self.url = url
        self.headers = {'Content-Type': 'application/json'}

    def read(self):
        return self.body

    def geturl(self):
        return self.url

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass


class SmokeHttpTests(unittest.TestCase):
    def test_scoring_posts_use_the_https_origin_resolved_by_health(self):
        expected = {'decision': 'Approve'}
        post_urls = []
        def open_request(request, **kwargs):
            if request.full_url.endswith('/api/health'):
                return Response(200, {'status': 'ok'}, 'https://example.com/api/health')
            if request.full_url.endswith('/api/options'):
                return Response(200, {}, request.full_url)
            post_urls.append(request.full_url)
            payload = json.loads(request.data)
            if payload.get('loan_amnt') == 0:
                return Response(400, {'field_errors': {'loan_amnt': 'invalid', 'annual_inc': 'invalid'}}, request.full_url)
            return Response(200, expected, request.full_url)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'deploy').mkdir()
            fixture = {'research_commit': 'test', 'cases': [{'name': 'example', 'request': {'loan_amnt': 12000}, 'expected': expected}]}
            (root / 'deploy/smoke-fixtures.json').write_text(json.dumps(fixture))
            output = io.StringIO()
            with patch.object(smoke_http, 'ROOT', root), patch.object(smoke_http, 'urlopen', side_effect=open_request), patch.object(sys, 'argv', ['smoke_http.py', 'http://example.com', '--api-only']), contextlib.redirect_stdout(output):
                smoke_http.main()
            self.assertEqual(post_urls, ['https://example.com/api/score', 'https://example.com/api/score'])
            self.assertEqual(json.loads(output.getvalue())['base_url'], 'https://example.com')

    def test_http_error_reports_status_and_body_instead_of_json_traceback(self):
        with self.assertRaisesRegex(RuntimeError, 'HTTP 502.*text/html.*Bad Gateway'):
            smoke_http.decode_json_response('/api/score', 502, b'<html>Bad Gateway</html>', 'text/html')

    def test_non_json_success_reports_the_unexpected_response(self):
        with self.assertRaisesRegex(RuntimeError, 'returned non-JSON'):
            smoke_http.decode_json_response('/api/score', 200, b'<html>Unexpected page</html>', 'text/html')


if __name__ == '__main__':
    unittest.main()
