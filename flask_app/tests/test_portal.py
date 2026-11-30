import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import app as portal


class PortalTests(unittest.TestCase):
    def setUp(self):
        self.client = portal.app.test_client()

    def test_options_and_score_report_the_artifact_decision_thresholds(self):
        metadata = json.loads((Path(__file__).resolve().parents[2] / 'lending_artifacts/metadata.json').read_text())
        expected = {
            'approve_below': metadata['approve_below'] * 100,
            'decline_from': metadata['decline_from'] * 100,
        }
        options = self.client.get('/api/options')
        score = self.client.post('/api/score', json={'loan_amnt': 12000, 'annual_inc': 64000})
        self.assertEqual(options.status_code, 200)
        self.assertEqual(score.status_code, 200)
        self.assertEqual(options.json['decision_thresholds_pct'], expected)
        self.assertEqual(score.json['decision_thresholds_pct'], expected)

    def test_portal_reports_a_missing_frontend_build(self):
        with tempfile.TemporaryDirectory() as directory:
            with patch.object(portal, 'FRONTEND_DIST', Path(directory)):
                response = self.client.get('/')
                self.assertEqual(response.status_code, 503)
                self.assertIn(b'npm run build', response.data)

    def test_flask_serves_the_frontend_and_public_assets(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'index.html').write_text('<html><body>Loan Officer Portal</body></html>')
            (root / 'logo.svg').write_text('<svg></svg>')
            with patch.object(portal, 'FRONTEND_DIST', root):
                with self.client.get('/') as response:
                    self.assertEqual(response.status_code, 200)
                    self.assertIn(b'Loan Officer Portal', response.data)
                with self.client.get('/logo.svg') as response:
                    self.assertEqual(response.status_code, 200)
                    self.assertEqual(response.data, b'<svg></svg>')
                self.assertEqual(self.client.get('/api/nonexistent').status_code, 404)


if __name__ == '__main__':
    unittest.main()
