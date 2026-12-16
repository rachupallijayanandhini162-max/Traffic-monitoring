import os
import secrets
from pathlib import Path

from dotenv import load_dotenv


BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

DATA_DIR = BASE_DIR / "data"
UPLOAD_DIR = DATA_DIR / "uploads"
PROCESSED_DIR = DATA_DIR / "processed"
MODEL_PATH = os.environ.get("TRAFFIC_MODEL_PATH", "yolov8n.pt")
MONGODB_URI = os.environ.get("MONGODB_URI", "").strip()
MONGODB_DATABASE = os.environ.get("MONGODB_DATABASE", "veyra_traffic").strip()

SECRET_KEY = os.environ.get("FLASK_SECRET_KEY") or secrets.token_hex(32)
ADMIN_USERNAME = os.environ.get("VEYRA_ADMIN_USERNAME", "").strip()
ADMIN_PASSWORD = os.environ.get("VEYRA_ADMIN_PASSWORD", "")
SESSION_COOKIE_SECURE = os.environ.get("SESSION_COOKIE_SECURE", "0") == "1"
MAX_CONTENT_LENGTH = 500 * 1024 * 1024
ALLOWED_VIDEO_EXTENSIONS = {".mp4", ".avi", ".mov", ".mkv", ".mpeg", ".mpg"}
CONFIDENCE_THRESHOLD = float(os.environ.get("TRAFFIC_CONFIDENCE", "0.35"))
LOW_DENSITY_MAX = int(os.environ.get("TRAFFIC_LOW_MAX", "20"))
MEDIUM_DENSITY_MAX = int(os.environ.get("TRAFFIC_MEDIUM_MAX", "60"))
VEHICLE_CLASSES = {2: "Car", 3: "Motorcycle", 5: "Bus", 7: "Truck"}
