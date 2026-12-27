# StreamNet – Real-Time Video Streaming and Sharing Platform

StreamNet is a full-stack **on-demand video streaming** web application built with **Python (Flask)**, **SQLite**, and **HTML5/CSS3/JavaScript**. It demonstrates core Computer Networks concepts—especially **HTTP Range Requests (`206 Partial Content`) over TCP**—and allows multiple devices on the same Wi-Fi network to upload, browse, and stream videos directly in a web browser.

---

## Features

- **Dark-Themed Responsive UI:** Modern `#0b0b0f` design with purple & blue accents, smooth hover animations, and mobile-friendly navigation.
- **Video Upload & Validation:** Upload `MP4`, `WebM`, or `MOV` files (up to 500 MB) with drag-and-drop, client-side duration detection, and live upload progress bar.
- **Progressive HTTP Range Streaming:** Streams video bytes on demand using `Range` headers (`206 Partial Content`, `416 Range Not Satisfiable`, and chunked `200 OK` fallback) without loading entire files into RAM.
- **Browse, Search & Filter:** Explore library with title/description search, category filter, and newest/oldest sorting.
- **HTML5 Video Player:** Play/pause, volume, mute, fullscreen, playback speed (`0.5x`–`2x`), `-10s` / `+10s` seek buttons, and related videos.
- **Real-Time Analytics Dashboard:** Displays real counts from SQLite (`videos` and `streaming_events`)—total videos, streaming requests (`206` / `200` / `416`), bytes transferred, approximate setup response time, estimated active sessions, and server Wi-Fi URL.
- **Multi-Device Wi-Fi Access:** Runs Flask on `0.0.0.0:5000` with `threaded=True` so phones and laptops on the same Wi-Fi can stream simultaneously.

---

## Folder Structure

```text
StreamNet/
├── app.py                  # Flask backend, routes, HTTP Range streaming, security
├── database.py             # SQLite schema & parameterized query helpers
├── requirements.txt        # Python dependencies (Flask)
├── README.md               # Documentation & Computer Networks viva guide
├── uploads/                # Uploaded video files stored safely on disk
├── database/
│   └── streamnet.db        # SQLite database (auto-created on startup)
├── templates/
│   ├── base.html           # Shared navbar, flash messages, footer
│   ├── index.html          # Home page (hero, featured, recent)
│   ├── explore.html        # Video library (search, filter, sort)
│   ├── upload.html         # Upload form with progress bar
│   ├── player.html         # HTML5 video player & related videos
│   └── dashboard.html      # Network & streaming analytics
└── static/
    ├── css/
    │   └── style.css       # Dark theme responsive stylesheet
    ├── js/
    │   └── script.js       # Upload progress, duration probe, player & dashboard JS
    └── thumbnails/         # Auto-generated SVG thumbnails
```

---

## Installation & Running on Windows 11 (PowerShell)

1. Open **Windows PowerShell** and navigate to the `StreamNet` folder:
   ```powershell
   cd C:\Users\vhars\Downloads\cn\StreamNet
   ```

2. *(Optional)* Create and activate a virtual environment:
   ```powershell
   python -m venv venv
   .\venv\Scripts\Activate.ps1
   ```

3. Install dependencies:
   ```powershell
   python -m pip install -r requirements.txt
   ```

4. Run the StreamNet server:
   ```powershell
   python app.py
   ```

5. Open in your browser:
   - **On this PC:** `http://127.0.0.1:5000`
   - **On another device (same Wi-Fi):** Check the **Wi-Fi/LAN URL** printed in the terminal or shown on the **Dashboard** page (e.g., `http://10.x.x.x:5000`).

> **Note:** If a second device cannot connect over Wi-Fi, open **Windows Security → Firewall & network protection → Allow an app through firewall** and allow Python (or TCP port `5000`) on **Private** networks.

---

## Architecture Overview

```mermaid
flowchart LR
    C1["Client Browser (PC)"] -- "HTTP/1.1 + Range Header" --> F["Flask Server (0.0.0.0:5000)"]
    C2["Client Browser (Phone on Wi-Fi)"] -- "HTTP/1.1 + Range Header" --> F
    F -- "206 Partial Content (1 MB chunks)" --> C1
    F -- "206 Partial Content (1 MB chunks)" --> C2
    F -- "SQL Queries (metadata & events)" --> DB[("SQLite streamnet.db")]
    F -- "Seek & Read Byte Slices" --> FS[("uploads/ Video Files")]
```

### API & Page Routes

| Route | Method | Description |
| --- | --- | --- |
| `/` | `GET` | Home page with hero, featured, and recent videos |
| `/explore` | `GET` | Library with `?q=`, `?category=`, `?sort=` filters |
| `/upload` | `GET`, `POST` | Upload form and file ingestion |
| `/video/<id>` | `GET` | HTML5 video player page |
| `/stream/<id>` | `GET` | Video streaming endpoint (`206`, `416`, `200`) |
| `/dashboard` | `GET` | Network & streaming statistics |
| `/api/videos` | `GET` | JSON list of videos (supports search/filter/sort) |
| `/api/stats` | `GET` | JSON dashboard stats & LAN network info |

---

## Computer Networks Concepts Mapping (Viva Guide)

| Layer / Concept | How StreamNet Demonstrates It |
| --- | --- |
| **Application Layer** | Uses **HTTP/1.1** methods (`GET`, `POST`), status codes (`200 OK`, `206 Partial Content`, `400 Bad Request`, `416 Range Not Satisfiable`), and headers (`Range`, `Content-Range`, `Accept-Ranges: bytes`, `Content-Length`). |
| **Transport Layer** | HTTP runs over **TCP**, providing reliable, ordered, error-checked byte-stream delivery for video chunks and uploads. *(This project does **not** use UDP or live RTP/RTSP broadcasting.)* |
| **Network Layer** | The Flask server binds to `0.0.0.0:5000` and exposes its **IPv4 LAN address** so client devices route requests to the host IP and port. |
| **Wireless Networks** | Any phone, tablet, or laptop connected to the **same Wi-Fi Access Point (LAN)** can access and stream videos concurrently over the wireless link. |
| **Multimedia Networking** | Progressive on-demand streaming splits video files into **1 MB chunks** and uses byte-range seeking so users can jump forward/backward without downloading the whole file first. |

### Limitations (Be Honest in Viva)
- Designed for **on-demand video streaming** on a local network (not live camera broadcasting or adaptive bitrate DASH/HLS).
- Active playback sessions are **estimated** as distinct `(client_ip, video_id)` pairs that made a streaming request in the last 5 minutes.
- Server response time shown on the dashboard is the approximate **header setup time** before chunk transmission begins.

---

## Testing Report

### Automated Verification (Passed)
| Test Case | Expected Result | Status |
| --- | --- | --- |
| All GET routes (`/`, `/explore`, `/upload`, `/dashboard`, `/api/videos`, `/api/stats`) | HTTP `200 OK` | Passed |
| Upload invalid file format (`.txt`) | Rejected with HTTP `400` | Passed |
| Upload valid `.mp4` video | Saved to `uploads/`, metadata in SQLite, SVG thumbnail created | Passed |
| Stream without `Range` header | HTTP `200 OK` with `Accept-Ranges: bytes` & exact bytes | Passed |
| Stream with `Range: bytes=0-99` | HTTP `206 Partial Content`, `Content-Range: bytes 0-99/<size>` | Passed |
| Stream with `Range: bytes=1000-` & `Range: bytes=-128` | HTTP `206 Partial Content` | Passed |
| Stream with invalid/out-of-bounds ranges | HTTP `416 Range Not Satisfiable` | Passed |
| 6 simultaneous Range requests (multithreaded) | All returned HTTP `206` with zero errors | Passed |
| Dashboard `/api/stats` accuracy | Matches logged `206`, `200`, `416` counts & bytes transferred | Passed |
| Path traversal check (`..\..\secret.txt`) | Clamped safely inside `uploads/` | Passed |

### Manual Checks for Your Demo
- Upload a real **MP4 (H.264/AAC)** video from the `/upload` page.
- Open Chrome DevTools (**F12 → Network → filter `stream`**) and seek forward/backward to show `206 Partial Content` live!
- Open the **Wi-Fi Access URL** on your phone and play the same video simultaneously with your laptop.

---

## College Project Demonstration Steps

1. Start Flask with `python app.py` and show the terminal displaying both `127.0.0.1:5000` and the Wi-Fi LAN IP URL.
2. Open **Home** and **Dashboard** to explain the dark UI, LAN IP, port, and HTTP-over-TCP architecture.
3. Go to **Upload**, try uploading a `.txt` file first (shows validation), then upload a real `.mp4` video and point out the progress bar.
4. Play the video on **Player** page. Open **DevTools → Network**, scrub the timeline forward and backward, and highlight the **`206 Partial Content`** status and **`Content-Range`** header.
5. Open the same URL on a **second device (phone on the same Wi-Fi)** and play the video simultaneously.
6. Return to **Dashboard** and click **Refresh Stats** to show real `206` request counts, bytes transferred, and estimated active sessions updated from SQLite.

---

## Common Viva Questions & Answers

**Q1. Why is HTTP `206 Partial Content` used instead of `200 OK`?**  
`200 OK` sends the entire file from byte 0. `206 Partial Content` sends only the requested byte range (`Content-Range: bytes start-end/total`), enabling instant playback and seeking without downloading the whole video first.

**Q2. What happens when a client requests an invalid byte range?**  
The server rejects it with HTTP `416 Range Not Satisfiable` and includes `Content-Range: bytes */<file_size>` so the client knows the valid file length.

**Q3. Does StreamNet use TCP or UDP?**  
It uses **TCP** because HTTP/1.1 runs on top of TCP. TCP guarantees reliable, in-order delivery of every byte of the video file.

**Q4. Why does `app.py` use `host="0.0.0.0"`?**  
`127.0.0.1` only accepts connections from the same computer. Binding to `0.0.0.0` listens on all network interfaces so other devices on the same Wi-Fi network can connect.

**Q5. How do you prevent loading huge videos into RAM?**  
`file_chunk_generator()` uses `file.seek(start)` and reads the video in **1 MB chunks**, yielding each chunk progressively via a Flask streaming `Response`.

**Q6. What security measures are implemented?**  
Extension whitelisting (`mp4`, `webm`, `mov`), max upload size (500 MB), `werkzeug.utils.secure_filename`, path traversal clamping (`os.path.realpath` + `os.path.commonpath`), and parameterized SQLite queries (`?`).
