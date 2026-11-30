from pathlib import Path
from flask import Flask, request, jsonify, send_from_directory
from flask_cors import CORS
from werkzeug.exceptions import BadRequest
import predictor

from application_schema import (
    TERM_OPTIONS, HOME_OWNERSHIP_OPTIONS,
    PURPOSE_OPTIONS,
    ApplicationValidationError,
)

FRONTEND_DIST = Path(__file__).parent / "frontend" / "dist"
app = Flask(__name__, static_folder=str(FRONTEND_DIST / "assets"), static_url_path="/assets")
CORS(app, resources={r"/api/*": {"origins": ["http://localhost:5173", "http://127.0.0.1:5173"]}})


@app.get("/")
def portal():
    if not (FRONTEND_DIST / "index.html").is_file():
        return "Build the frontend first: cd flask_app/frontend && npm ci && npm run build", 503
    return send_from_directory(FRONTEND_DIST, "index.html")


@app.get("/<path:filename>")
def frontend_file(filename):
    # Serve the built logo and icons; unknown paths remain 404s.
    return send_from_directory(FRONTEND_DIST, filename)

# ---------------------------------------------------------------------------
# API routes
# ---------------------------------------------------------------------------

@app.route("/api/options", methods=["GET"])
def options():
    """Return all dropdown options and training-period defaults for the form."""
    return jsonify({
        "defaults": predictor.DEFAULTS,
        "decision_thresholds_pct": predictor.DECISION_THRESHOLDS_PCT,
        "term_options": TERM_OPTIONS,
        "home_ownership_options": HOME_OWNERSHIP_OPTIONS,
        "purpose_options": PURPOSE_OPTIONS,
    })


@app.route("/api/score", methods=["POST"])
def score():
    """Accept a JSON object of form values and return the risk assessment."""
    if not request.is_json:
        return jsonify(error="Send the application as JSON."), 415
    try:
        data = request.get_json()
    except BadRequest:
        return jsonify(error="The application contains invalid JSON."), 400
    try:
        return jsonify(predictor.score(data))
    except ApplicationValidationError as error:
        return jsonify(error=str(error), field_errors=error.errors), 400


@app.route("/api/health", methods=["GET"])
def health():
    # Imports must succeed before this route can serve; no expensive prediction.
    return jsonify(status="ok")


if __name__ == "__main__":
    app.run(host="127.0.0.1", debug=False, port=5001)
