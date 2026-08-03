# Multi-Camera Object/Product Counter System (Dynamic AI + Analytics Dashboard)

A production-ready, scalable multi-camera product and object counting application built with Python (FastAPI), OpenCV, YOLO, ByteTrack object tracking, and SQLite. Features a modern dark-mode analytics dashboard and interactive camera management.

---

## 🌟 Core Features

- **Dynamic YOLO Model Handling**: Upload custom YOLO models (`.pt` or `.onnx`). Automatically extracts class labels and allows per-camera selection of target classes (e.g. count `box` only).
- **Multi-Camera Scalability**: Independent asynchronous threads per RTSP camera stream, with auto-reconnection and health status monitoring.
- **Tracking-Based Line Crossing Counter**: Prevents duplicate counting using unique persistent track IDs. Supports IN/OUT counts, direction flipping, and tolerance dead-band to prevent line flicker.
- **ROI Modes**: Line Crossing (IN/OUT), Rectangle ROI (Occupancy), and Polygon ROI.
- **Real-Time MJPEG Streaming**: Stream live annotated video overlay showing bounding boxes, track IDs, ROI lines, and live counters.
- **Analytics Dashboard**: Real-time traffic monitoring with Chart.js charts (Hourly, Daily, Weekly, Monthly, Custom ranges).

---

## 🏗 System Architecture

```
object-counter/
├── app.py                     # FastAPI application entrypoint
├── config.py                  # Environment settings parser
├── database.py                # SQLite database interface & schema
├── .env                       # Runtime environment variables
├── .env.example               # Template environment configuration
├── requirements.txt           # Python dependencies
├── detection/
│   ├── __init__.py
│   └── detector.py            # YOLO detector wrapper (ultralytics + fallback)
├── tracker/
│   ├── __init__.py
│   └── tracker.py             # Centroid + ByteTrack tracking logic
├── services/
│   ├── __init__.py
│   ├── camera_service.py      # Async multi-camera pipeline manager
│   ├── counting_service.py    # Line crossing & ROI occupancy logic
│   └── analytics_service.py   # Aggregation & traffic analytics queries
├── routes/
│   ├── __init__.py
│   ├── dashboard.py           # HTML template views
│   ├── cameras.py             # Camera CRUD API
│   ├── models.py              # Model upload & class extraction API
│   ├── analytics.py           # Traffic data & clear logs API
│   ├── settings_route.py      # Settings key-value API
│   └── stream.py              # MJPEG stream endpoint
├── static/
│   ├── css/
│   │   └── main.css           # Modern dark mode design tokens & styling
│   └── js/
│       └── core.js            # Core JS API helpers & UI utilities
├── templates/
│   ├── base.html              # Layout base template
│   ├── dashboard.html         # Main stats & live overview
│   ├── live.html              # Multi-camera grid viewer
│   ├── cameras.html           # Camera & ROI configuration
│   ├── models.html            # AI model uploader
│   ├── analytics.html         # Traffic charts & breakdowns
│   ├── settings.html          # Global settings
│   └── demo.html              # Product showcase page
├── models/                    # Uploaded YOLO model files (.pt/.onnx)
└── logs/                      # Application logs
```

---

## ⚡ Quick Start

### 1. Install Dependencies
```bash
pip install -r requirements.txt
```

### 2. Configure Environment
```bash
cp .env.example .env
```

### 3. Run Application
```bash
python app.py
```
Open **http://localhost:8000** in your browser.

---

## ⚙️ Camera Setup & RTSP Streams
- Add RTSP streams via **Cameras** page (e.g. `rtsp://user:pass@192.168.1.100:554/stream`).
- For testing without hardware cameras, use `webcam:0` or demo webcam mode.
- Define ROI line coordinates and class filters under camera edit settings.
