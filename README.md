# Veyra — Smart Traffic Monitoring and Vehicle Detection

Veyra is a web application for detecting, tracking, and counting vehicles in traffic videos and browser camera feeds. It uses an Ultralytics YOLOv8 pretrained COCO model, OpenCV, a lightweight centroid tracker, Flask, SQLite by default (or optional MongoDB Atlas), and Chart.js.

## Problem statement

Traffic footage contains useful information about vehicle mix and traffic volume, but reviewing it manually is slow and inconsistent. Veyra automates basic vehicle identification and session reporting, processes video locally, and stores traffic records in a local SQLite database by default.

## Objectives

- Detect and classify supported vehicle types from video frames.
- Associate detections between adjacent frames to count unique tracked vehicles.
- Summarize vehicle counts and estimated traffic density per session.
- Provide dashboard, analytics, live camera, and CSV report workflows.

## Features

- Dashboard totals and category counts are computed from completed detection sessions in local SQLite by default, or MongoDB when configured.
- Upload and process MP4, AVI, MOV, MKV, MPEG, and MPG videos, up to 500 MB.
- YOLO bounding boxes include vehicle class, confidence, and a tracked object ID.
- Browser-camera monitoring through `getUserMedia` (localhost or HTTPS required).
- Analytics charts display stored category, density, and session-count data.
- CSV download includes processing time, status, duration, and per-category results.
- Private uploaded videos are stored under `data\uploads`; generated videos are under `data\processed` and served only through a session-validated route.
- Density thresholds and model confidence are configurable with environment variables.

The standard COCO model detects cars, motorcycles, buses, and trucks. Auto-rickshaws are intentionally not reported because the pretrained model does not provide a reliable auto-rickshaw class. Detection and centroid-based tracking are estimates; long occlusions or unusual camera angles can cause tracking IDs to split.

## Technology stack

| Area | Technology |
| --- | --- |
| Backend | Python 3.10+, Flask |
| Detection | Ultralytics YOLOv8, OpenCV |
| Tracking | In-app centroid association |
| Frontend | HTML5, CSS3, JavaScript |
| Charts | Chart.js |
| Persistence | SQLite (default), optional MongoDB Atlas with PyMongo |

## Project architecture

```text
traffic-monitoring/
├── app.py                     # Flask pages, API routes, reports, media delivery
├── config.py                  # Model, file, upload, confidence, density settings
├── requirements.txt
├── detection/
│   ├── detector.py            # YOLO inference and frame-by-frame video processing
│   ├── tracker.py             # Centroid-based object ID association
│   └── traffic_analyzer.py    # Density classification and count helpers
├── database/
│   └── db.py                  # SQLite or MongoDB persistence and queries
├── templates/                 # Dashboard and application pages
├── static/
│   ├── css/style.css
│   └── js/main.js
├── models/                    # Optional location for a local model override
└── data/
    ├── uploads/               # Private source videos (local)
    └── processed/             # Annotated output videos (local)
```

Traffic session records, live snapshots, report summaries, and analytics are stored in `data\traffic.db` by default. To use MongoDB Atlas instead, configure `MONGODB_URI` and `MONGODB_DATABASE`. Video files remain in the local `data` directory.

## Windows and VS Code installation

1. Open this project folder in VS Code and open **Terminal → New Terminal**.
2. Create and activate a virtual environment:

   ```powershell
   py -3 -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```

   If PowerShell blocks activation for this terminal, run:

   ```powershell
   Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
   .\.venv\Scripts\Activate.ps1
   ```

3. Install dependencies:

   ```powershell
   python -m pip install --upgrade pip
   pip install -r requirements.txt
   ```

   Veyra loads settings from the project-root `.env` file. It is excluded from Git; keep database and admin credentials there, not in source files.

4. On first detection, Ultralytics automatically downloads the pretrained `yolov8n.pt` weights if they are not already available. Internet access is needed for this first download. To use a model file you already have:

   ```powershell
   $env:TRAFFIC_MODEL_PATH = "C:\full\path\to\your-model.pt"
   ```

   The configured model must use compatible COCO class IDs (car 2, motorcycle 3, bus 5, truck 7) for the built-in labels.

5. Optionally adjust model confidence and density thresholds before launch:

   ```powershell
   $env:TRAFFIC_CONFIDENCE = "0.35"
   $env:TRAFFIC_LOW_MAX = "20"
   $env:TRAFFIC_MEDIUM_MAX = "60"
   ```

6. (Optional) Configure MongoDB Atlas in `.env` to use it instead of the default local SQLite database. Replace the placeholders with your complete Atlas driver URI and a database name. URL-encode any special characters in the URI username or password. Do not commit or share the URI:

   ```dotenv
   MONGODB_URI=mongodb+srv://<db-user>:<url-encoded-password>@<cluster-host>/?retryWrites=true&w=majority&appName=Veyra
   MONGODB_DATABASE=veyra_traffic
   ```

   The password placeholder in the URI must be replaced with the real database user's password locally. The app pings MongoDB and creates required indexes when the first data request runs. Ensure the Atlas network access list allows this machine and that the database user has read/write access. Skip this step to use `data\traffic.db`.

7. Configure a private admin login and a stable Flask session key in `.env`. Replace the sample username and password with your own; do not commit or share these values:

   ```dotenv
   VEYRA_ADMIN_USERNAME=your-admin-username
   VEYRA_ADMIN_PASSWORD=replace-with-a-long-unique-password
   FLASK_SECRET_KEY=replace-with-a-random-secret
   ```

   The password is hashed in memory when the application starts. There is no default account or public registration. If credentials are not configured, the login page displays setup instructions and sign-in remains disabled.

8. Start the server:

   ```powershell
   python app.py
   ```

9. Open [http://127.0.0.1:5000](http://127.0.0.1:5000) and sign in with the configured admin credentials. For live camera use, allow camera access in the browser. Browsers require localhost or HTTPS for camera access.

Sessions use HTTP-only, same-site cookies and expire after 12 hours. State-changing form and API requests require a CSRF token. Use `SESSION_COOKIE_SECURE=1` when serving over HTTPS. For GPU inference, install the PyTorch build appropriate for your CUDA setup before running `pip install -r requirements.txt`; CPU inference works but can be slower. Do not expose Flask's development server directly to the public internet.

## How to use

1. Go to **Vehicle Detection**, choose or drop a video, and run detection. The request processes frames sequentially; keep the page open until completion.
2. Review the annotated output and unique vehicle counts. Completed sessions are saved automatically.
3. Go to **Live Monitoring** to start a browser camera session and stop it to save its final count.
4. Review data-backed charts under **Traffic Analytics** and download a report under **Reports**.

## Tests

Run the focused unit tests with:

```powershell
python -m unittest discover -s tests -v
```

The tests cover page and API routing, upload validation, SQLite and MongoDB persistence behavior, frame processing with tracked IDs, and density thresholds. MongoDB tests use an in-memory fake interface, so they do not require Atlas credentials or a live database. Tests do not require a model download or camera access.

## Screenshots

Add screenshots of the dashboard, detection output, analytics, and reports here after running the application.

## Future enhancements

- Integrate a dedicated multi-object tracker such as ByteTrack for improved handling of occlusion.
- Add configurable virtual counting lines and direction-of-travel reports.
- Support RTSP/network camera sources with authentication and access controls.
- Add retention settings and administrative session management.
- Provide background job processing and progress reporting for long videos.
