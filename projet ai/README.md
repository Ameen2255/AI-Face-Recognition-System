# Face Recognition Attendance + Student Management System

Full-stack Flask application that combines a live face-recognition attendance flow with a comprehensive admin panel for student, fee, and attendance management.

## Features

- **Admin Portal**
  - Secure login with session management
  - Student CRUD (name, batch, student ID, admission year, profile photo)
  - Face dataset management (upload images or capture snapshots)
  - Fee tracking (total, paid, balance, payment history)
  - Attendance dashboard with CSV export
  - Student profile page embeds live camera feed with zoom controls and capture
- **Live Recognition Page**
  - Standalone camera page with minimal UI
  - Real-time face detection with bounding boxes
  - Instant attendance marking + duplicate prevention
  - Lightweight recognition info popup (name, batch, student ID, time, status)
- **Camera & Recognition**
  - Shared camera manager using OpenCV
  - Digital zoom with cropping
  - Face encodings powered by `face_recognition`
  - Automatic persistence of attendance results

## Project Structure

```
.
├── app
│   ├── __init__.py
│   ├── camera.py
│   ├── config.py
│   ├── face_utils.py
│   ├── models.py
│   ├── routes
│   │   ├── admin.py
│   │   └── live.py
│   ├── services
│   │   ├── attendance.py
│   │   └── fees.py
│   ├── static
│   │   ├── css/style.css
│   │   └── js/live.js
│   └── templates
│       ├── admin/...
│       └── live/index.html
├── requirements.txt
├── run.py
└── README.md
```

## Getting Started

1. **Install dependencies**
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   ```

2. **Configure environment**
   - Copy `.env.example` to `.env` (generated after first run) to override defaults:
     ```
     FLASK_APP=run.py
     FLASK_DEBUG=1
     SECRET_KEY=replace-me
     DATABASE_URL=sqlite:///instance/app.db
     CAMERA_INDEX=0
     ```

3. **Initialize database**
   ```bash
   flask db-init   # custom CLI command defined in run.py
   flask seed-admin --username admin --password admin123
   ```

4. **Run the server**
   ```bash
   flask run --host 0.0.0.0 --port 5000
   ```

5. **Access the app**
   - Admin panel: `http://localhost:5000/admin/login`
   - Live recognition page: `http://localhost:5000/live`

## Notes

- The camera must be accessible to the machine running Flask.
- Face recognition requires high-quality face samples; add multiple images for better accuracy.
- Attendance marking is per-day; repeated detections within the same day simply show “Already marked”.
- Fee data never leaks to the live recognition API.

## Future Enhancements

- Add role-based access for multiple admins.
- Integrate cloud storage for photos.
- Support multiple camera streams simultaneously.

