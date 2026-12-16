# Veyra Smart Traffic Monitoring System

## Project overview

Veyra is a web application that analyzes traffic videos and browser-camera feeds. It detects supported vehicle classes, tracks them across frames, estimates traffic density, and stores session results for dashboards, analytics, and CSV reports.

## Problem statement

Manually reviewing traffic footage to understand vehicle volume and composition takes time and can be inconsistent. Veyra applies computer vision to automate basic vehicle detection and session reporting while keeping video processing on the local machine.

## Objectives

- Detect cars, motorcycles, buses, and trucks in supported video sources.
- Associate detections between frames and estimate unique vehicle counts.
- Summarize counts and classify session traffic density.
- Provide a dashboard, live camera workflow, analytics, and downloadable reports.
- Store traffic records locally by default, with optional MongoDB Atlas persistence.

## Main features

- **Video detection:** Upload MP4, AVI, MOV, MKV, MPEG, or MPG video files up to 500 MB.
- **Object detection:** Use a pretrained YOLOv8 COCO model to identify supported vehicle classes and draw labeled bounding boxes.
- **Vehicle tracking:** Use centroid association to maintain track IDs across adjacent frames.
- **Live monitoring:** Process camera frames from a browser using `getUserMedia` on localhost or HTTPS.
- **Traffic dashboard:** View completed-session totals, vehicle category counts, latest density, and recent sessions.
- **Analytics and reports:** Review category and density summaries and download session records as CSV.
- **Video handling:** Keep source and processed videos under the local `data` directory; processed videos are served through an authenticated, session-validated route.

The standard COCO model does not provide a reliable auto-rickshaw category, so that class is not reported.

## Technology stack

| Component | Technology |
| --- | --- |
| Backend and web routes | Python, Flask |
| Object detection | Ultralytics YOLOv8, OpenCV |
| Object tracking | In-app centroid tracker |
| Frontend | HTML, CSS, JavaScript |
| Charts | Chart.js |
| Configuration | `.env`, python-dotenv |
| Persistence | SQLite by default; optional MongoDB Atlas with PyMongo |

## Architecture

1. The browser renders pages from Flask/Jinja templates and uses JavaScript to call application APIs.
2. The Flask application validates authentication, CSRF tokens, and uploaded video types.
3. The detection module runs inference on video frames, annotates detections, and associates object IDs.
4. The traffic analyzer aggregates vehicle counts and classifies traffic density.
5. The database module stores session results and live snapshots in SQLite or, when configured, MongoDB.
6. Dashboard, analytics, and report routes read stored session records.

### Key project files

- `app.py` — Flask pages, API routes, authentication, uploads, media delivery, and CSV export.
- `config.py` — Environment configuration, file locations, upload limits, and detection thresholds.
- `detection/detector.py` — YOLO inference and frame-by-frame video processing.
- `detection/tracker.py` — Centroid-based object ID association.
- `detection/traffic_analyzer.py` — Vehicle-count and density helpers.
- `database/db.py` — SQLite and MongoDB persistence operations.
- `templates/` — Login, dashboard, detection, live monitoring, analytics, reports, and information pages.
- `static/` — Frontend styles, JavaScript, and image assets.
- `tests/` — Application route, persistence, tracking, and density tests.

## Data and persistence

By default, Veyra stores traffic sessions and live snapshots in `data/traffic.db`. MongoDB Atlas can be selected by setting `MONGODB_URI` and `MONGODB_DATABASE` in the local `.env` file. Video files remain on the local filesystem in `data/uploads` and `data/processed`.

The session data includes source name and type, processing status, timestamp, total and per-category vehicle counts, traffic density, processing duration, and any processing error.

## Security considerations

- Admin sign-in is configured locally; there is no public registration.
- Passwords are hashed in memory for login verification.
- State-changing requests require a CSRF token.
- Session cookies are HTTP-only and use same-site protection; sessions expire after 12 hours.
- Uploaded source videos are not made publicly accessible.
- Keep `.env` private and excluded from version control. Never place database credentials or admin passwords in project documentation or source control.
- Use HTTPS and set `SESSION_COOKIE_SECURE=1` when deploying behind HTTPS.
- Do not expose Flask's development server directly to the public internet.

## Setup and operation

1. Use Python 3.10 or newer and install dependencies with `pip install -r requirements.txt`.
2. Set admin credentials and a stable Flask secret key in the local `.env` file.
3. To use MongoDB Atlas, set its connection URI and database name in `.env`; otherwise, the app uses local SQLite.
4. Start the application with `python app.py`.
5. Open `http://127.0.0.1:5000` and sign in.
6. Upload a traffic video from **Vehicle Detection**, or allow browser camera access from **Live Monitoring**.
7. Review session totals in the dashboard and analytics pages, or export them from Reports.

On the first detection run, Ultralytics may download the model weights if they are not already available locally. CPU inference is supported; processing may be slower than on a suitable GPU.

## Testing

Run the test suite from the project root:

```powershell
python -m unittest discover -s tests -v
```

Tests cover page and API routing, authentication and CSRF behavior, upload validation, SQLite/MongoDB persistence paths, vehicle tracking, video-frame processing, and density thresholds. They do not require a live camera or a model download.

## Known limitations

- Detection and tracking are estimates; unusual camera angles, occlusion, or abrupt movement may reduce accuracy or split track IDs.
- Supported vehicle classes depend on the configured model's compatible COCO class IDs.
- Long video requests are processed sequentially rather than through a background job queue.
- Browser camera access requires localhost or HTTPS and user permission.

## Possible future improvements

- Add a stronger multi-object tracker for improved occlusion handling.
- Add configurable counting lines and direction-of-travel summaries.
- Add background processing with progress updates for long videos.
- Support secured network camera sources and configurable data-retention controls.
