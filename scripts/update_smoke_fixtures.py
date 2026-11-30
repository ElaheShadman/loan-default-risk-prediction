"""Record reviewed example predictions and artifact hashes for a new model release."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'flask_app'))
from wsgi import app


def main():
    examples = json.loads((ROOT / 'flask_app/frontend/src/lib/application-examples.json').read_text())
    model_commit = subprocess.check_output(
        ['git', 'log', '-1', '--format=%H', '--', 'lending_artifacts'], cwd=ROOT, text=True
    ).strip()
    artifact_dir = ROOT / 'lending_artifacts'
    fixtures = {
        'research_commit': model_commit,
        'artifact_sha256': {
            name: hashlib.sha256((artifact_dir / name).read_bytes()).hexdigest()
            for name in ['metadata.json', 'platt_calibrator.joblib', 'xgb_risk_model.joblib']
        },
        'cases': [],
    }
    client = app.test_client()
    for example in examples:
        request = dict(example['form'])
        request['dti'] = f"{float(example['monthlyDebtPayments']) * 1200 / float(request['annual_inc']):.1f}"
        response = client.post('/api/score', json=request)
        if response.status_code != 200:
            raise RuntimeError(f"Example {example['title']} failed: {response.status_code}")
        if response.json['decision'] != example['expectedDecision'] or response.json['risk_tier'] != example['expectedRiskTier']:
            raise RuntimeError(f"Review example {example['title']} before recording new fixtures")
        fixtures['cases'].append({'name': example['title'], 'request': request, 'expected': response.json})
    path = ROOT / 'deploy/smoke-fixtures.json'
    path.write_text(json.dumps(fixtures, indent=2) + '\n')
    print(f'Recorded {len(fixtures["cases"])} reviewed examples in {path.relative_to(ROOT)}')


if __name__ == '__main__':
    main()
