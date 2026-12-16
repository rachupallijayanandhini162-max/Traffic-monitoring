import base64
import hmac
import csv
import io
import logging
import os
import secrets
import threading
import time
import uuid
from datetime import timedelta
from pathlib import Path

from flask import Flask, Response, jsonify, redirect, render_template, request, send_file, session, url_for
from pymongo.errors import PyMongoError
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename

from config import (
    ADMIN_PASSWORD,
    ADMIN_USERNAME,
    ALLOWED_VIDEO_EXTENSIONS,
    MAX_CONTENT_LENGTH,
    PROCESSED_DIR,
    SESSION_COOKIE_SECURE,
    SECRET_KEY,
    UPLOAD_DIR,
)
from database.db import (
    DatabaseConfigurationError,
    create_session,
    finish_session,
    get_analytics,
    get_dashboard_stats,
    get_session,
    get_sessions,
    init_db,
    save_live_snapshot,
)
from detection.detector import detector, process_video
from detection.tracker import CentroidTracker
from detection.traffic_analyzer import classify_density, empty_counts


app = Flask(__name__)
app.config.update(
    SECRET_KEY=SECRET_KEY,
    MAX_CONTENT_LENGTH=MAX_CONTENT_LENGTH,
    ADMIN_USERNAME=ADMIN_USERNAME,
    ADMIN_PASSWORD_HASH=generate_password_hash(ADMIN_PASSWORD) if ADMIN_PASSWORD else "",
    PERMANENT_SESSION_LIFETIME=timedelta(hours=12),
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=SESSION_COOKIE_SECURE,
)
app.config["JSON_SORT_KEYS"] = False
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
PROCESSED_DIR.mkdir(parents=True, exist_ok=True)

live_sessions = {}
live_lock = threading.Lock()


@app.context_processor
def provide_csrf_token():
    token = session.get("csrf_token")
    if not token:
        token = secrets.token_urlsafe(32)
        session["csrf_token"] = token
    return {"csrf_token": token}


@app.before_request
def require_authentication():
    if request.endpoint in {"login", "static"}:
        return None
    if session.get("authenticated") is True:
        return None
    if request.path.startswith("/api/") or request.endpoint == "processed_video":
        return jsonify(error="Sign in to access Veyra."), 401
    return redirect(url_for("login", next=request.path))


@app.before_request
def protect_state_changes():
    if request.method not in {"POST", "PUT", "PATCH", "DELETE"}:
        return None
    expected = session.get("csrf_token", "")
    supplied = request.headers.get("X-CSRF-Token") or request.form.get("csrf_token", "")
    if expected and supplied and hmac.compare_digest(expected, supplied):
        return None
    if request.path.startswith("/api/"):
        return jsonify(error="Security token expired. Refresh the page and try again."), 400
    return render_template(
        "login.html",
        error="Security token expired. Refresh the page and try again.",
        setup_required=not bool(app.config["ADMIN_USERNAME"] and app.config["ADMIN_PASSWORD_HASH"]),
    ), 400


@app.errorhandler(413)
def request_too_large(_error):
    return jsonify(error="The upload exceeds the 500 MB limit."), 413


def _database_unavailable(error):
    logger.error("MongoDB request failed: %s", error)
    message = (
        "Veyra could not reach MongoDB. Check MONGODB_URI, the Atlas network access list, "
        "and the database user's permissions."
    )
    if request.path.startswith("/api/"):
        return jsonify(error=message), 503
    return render_template("database_error.html", error_message=message), 503


@app.errorhandler(DatabaseConfigurationError)
def mongo_not_configured(error):
    return _database_unavailable(error)


@app.errorhandler(PyMongoError)
def mongo_unavailable(error):
    return _database_unavailable(error)


@app.route("/login", methods=["GET", "POST"])
def login():
    if session.get("authenticated") is True:
        return redirect(url_for("dashboard"))
    setup_required = not bool(app.config["ADMIN_USERNAME"] and app.config["ADMIN_PASSWORD_HASH"])
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        configured_username = app.config["ADMIN_USERNAME"]
        password_hash = app.config["ADMIN_PASSWORD_HASH"]
        valid_login = (
            not setup_required
            and len(username) <= 128
            and len(password) <= 1024
            and hmac.compare_digest(username.encode("utf-8"), configured_username.encode("utf-8"))
            and check_password_hash(password_hash, password)
        )
        if valid_login:
            session.clear()
            session.permanent = True
            session["authenticated"] = True
            session["username"] = configured_username
            session["csrf_token"] = secrets.token_urlsafe(32)
            return redirect(url_for("dashboard"))
        message = (
            "Admin credentials are not configured. Set VEYRA_ADMIN_USERNAME and "
            "VEYRA_ADMIN_PASSWORD in PowerShell, then restart Veyra."
            if setup_required
            else "The username or password is incorrect."
        )
        return render_template("login.html", error=message, setup_required=setup_required), 401
    return render_template("login.html", error=None, setup_required=setup_required)


@app.post("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.route("/")
def dashboard():
    return render_template("index.html", stats=get_dashboard_stats())


@app.route("/detection")
def detection_page():
    return render_template("detection.html")


@app.route("/live")
def live_page():
    return render_template("live.html")


@app.route("/analytics")
def analytics_page():
    return render_template("analytics.html", analytics=get_analytics())


@app.route("/reports")
def reports_page():
    return render_template("reports.html", sessions=get_sessions())


@app.route("/about")
def about_page():
    return render_template("about.html")


@app.post("/api/videos")
def upload_video():
    uploaded = request.files.get("video")
    if uploaded is None or not uploaded.filename:
        return jsonify(error="Choose a video file to upload."), 400
    safe_name = secure_filename(uploaded.filename)
    extension = Path(safe_name).suffix.lower()
    if extension not in ALLOWED_VIDEO_EXTENSIONS:
        return jsonify(error="Unsupported file type. Upload MP4, AVI, MOV, MKV, MPEG, or MPG."), 400

    init_db()
    session_id = uuid.uuid4().hex
    input_path = UPLOAD_DIR / f"{session_id}{extension}"
    output_path = PROCESSED_DIR / f"{session_id}.mp4"
    uploaded.save(input_path)
    create_session(session_id, safe_name, "video")
    started = time.monotonic()
    try:
        counts, duration = process_video(input_path, output_path)
        finish_session(
            session_id,
            counts,
            classify_density(sum(counts.values())),
            time.monotonic() - started,
        )
        return jsonify(
            session_id=session_id,
            counts=counts,
            total=sum(counts.values()),
            density=classify_density(sum(counts.values())),
            duration_seconds=round(duration, 2),
            video_url=f"/media/{session_id}",
            message="Video processing completed.",
        )
    except Exception as error:
        logger.exception("Video processing failed for session %s", session_id)
        finish_session(session_id, empty_counts(), "Unknown", time.monotonic() - started, "failed", str(error))
        return jsonify(error=f"Video processing failed: {error}"), 422


@app.get("/media/<session_id>")
def processed_video(session_id):
    if len(session_id) != 32 or any(char not in "0123456789abcdef" for char in session_id):
        return jsonify(error="Video not found."), 404
    record = get_session(session_id)
    output_path = PROCESSED_DIR / f"{session_id}.mp4"
    if not record or record["status"] != "completed" or not output_path.is_file():
        return jsonify(error="Processed video not found."), 404
    return send_file(output_path, mimetype="video/mp4", conditional=True)


@app.post("/api/live/start")
def start_live():
    session_id = uuid.uuid4().hex
    create_session(session_id, "Browser camera", "live")
    with live_lock:
        live_sessions[session_id] = {
            "tracker": CentroidTracker(),
            "counted": {},
            "counts": empty_counts(),
            "started": time.monotonic(),
            "last_snapshot": time.monotonic(),
        }
    return jsonify(session_id=session_id)


@app.post("/api/live/frame")
def live_frame():
    payload = request.get_json(silent=True) or {}
    session_id = payload.get("session_id", "")
    image_data = payload.get("image", "")
    with live_lock:
        state = live_sessions.get(session_id)
    if state is None:
        return jsonify(error="Live session is not active. Start the camera again."), 404
    if not isinstance(image_data, str) or "," not in image_data:
        return jsonify(error="Camera frame data is invalid."), 400
    try:
        import cv2
        import numpy as np

        encoded = base64.b64decode(image_data.split(",", 1)[1], validate=True)
        frame = cv2.imdecode(np.frombuffer(encoded, dtype=np.uint8), cv2.IMREAD_COLOR)
        if frame is None:
            raise ValueError("Invalid image data")
        annotated, detections, track_ids = detector.detect(frame, state["tracker"])
    except Exception as error:
        logger.exception("Live detection failed")
        return jsonify(error=f"Could not process camera frame: {error}"), 422

    for index, track_id in track_ids.items():
        class_name = detections[index]["class_name"]
        state["counted"].setdefault(track_id, class_name)
    state["counts"] = empty_counts()
    for class_name in state["counted"].values():
        state["counts"][class_name] += 1

    ok, encoded_frame = cv2.imencode(".jpg", annotated, [cv2.IMWRITE_JPEG_QUALITY, 78])
    if not ok:
        return jsonify(error="Could not encode the annotated camera frame."), 500
    now = time.monotonic()
    if now - state["last_snapshot"] >= 5:
        save_live_snapshot(session_id, state["counts"])
        state["last_snapshot"] = now
    return jsonify(
        image="data:image/jpeg;base64," + base64.b64encode(encoded_frame).decode("ascii"),
        counts=state["counts"],
        total=sum(state["counts"].values()),
        density=classify_density(sum(state["counts"].values())),
        visible=len(detections),
    )


@app.post("/api/live/stop")
def stop_live():
    payload = request.get_json(silent=True) or {}
    session_id = payload.get("session_id", "")
    with live_lock:
        state = live_sessions.pop(session_id, None)
    if state is None:
        return jsonify(error="Live session is not active."), 404
    counts = state["counts"]
    finish_session(
        session_id,
        counts,
        classify_density(sum(counts.values())),
        time.monotonic() - state["started"],
    )
    return jsonify(message="Live monitoring session saved.", counts=counts)


@app.get("/api/dashboard")
def dashboard_data():
    return jsonify(get_dashboard_stats())


@app.get("/api/analytics")
def analytics_data():
    return jsonify(get_analytics())


@app.get("/api/reports.csv")
def export_reports():
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(
        [
            "Session ID",
            "Source",
            "Source Type",
            "Processed At (UTC)",
            "Status",
            "Total Vehicles",
            "Cars",
            "Motorcycles",
            "Buses",
            "Trucks",
            "Traffic Density",
            "Duration (seconds)",
        ]
    )
    for item in get_sessions(1000):
        writer.writerow(
            [
                item["id"],
                item["source_name"],
                item["source_type"],
                item["created_at"],
                item["status"],
                item["total_count"],
                item["car_count"],
                item["motorcycle_count"],
                item["bus_count"],
                item["truck_count"],
                item["density"],
                item["duration_seconds"],
            ]
        )
    response = Response(output.getvalue(), mimetype="text/csv")
    response.headers["Content-Disposition"] = "attachment; filename=traffic-report.csv"
    return response


if __name__ == "__main__":
    app.run(
        host="127.0.0.1",
        port=5000,
        debug=os.environ.get("FLASK_DEBUG") == "1",
        threaded=True,
    )
