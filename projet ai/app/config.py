import os
from pathlib import Path


class Config:
    BASE_DIR = Path(__file__).resolve().parent.parent
    INSTANCE_DIR = BASE_DIR / "instance"
    INSTANCE_DIR.mkdir(parents=True, exist_ok=True)
    SECRET_KEY = os.environ.get("SECRET_KEY", "dev-secret-key")
    SQLALCHEMY_DATABASE_URI = os.environ.get(
        "DATABASE_URL",
        f"sqlite:///{INSTANCE_DIR / 'app.db'}",
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    UPLOAD_FOLDER = BASE_DIR / "app" / "static" / "uploads"
    PROFILE_UPLOAD_FOLDER = UPLOAD_FOLDER / "profile_photos"
    FACE_UPLOAD_FOLDER = UPLOAD_FOLDER / "faces"
    ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg"}
    CAMERA_INDEX = int(os.environ.get("CAMERA_INDEX", "0"))

    # ensure upload folders exist
    PROFILE_UPLOAD_FOLDER.mkdir(parents=True, exist_ok=True)
    FACE_UPLOAD_FOLDER.mkdir(parents=True, exist_ok=True)
    PITCHER_FOLDER = BASE_DIR / "app" / "static" / "pitchers"
    PITCHER_FOLDER.mkdir(parents=True, exist_ok=True)

