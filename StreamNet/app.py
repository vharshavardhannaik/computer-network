"""
app.py - Main Flask backend for StreamNet.

Demonstrates Computer Networks concepts:
- Application Layer: HTTP endpoints for upload, browsing, APIs, and streaming.
- Transport Layer: Runs HTTP over TCP (reliable, ordered byte delivery).
- Network Layer: Binds to 0.0.0.0 and exposes the host LAN IP for clients.
- Wireless Networks: Accessible from phones/laptops on the same Wi-Fi network.
- Multimedia Networking: Progressive on-demand video streaming via HTTP Range
  Requests (206 Partial Content / 416 Range Not Satisfiable) without loading
  the entire video into server memory.
"""

from datetime import datetime
import html
import mimetypes
import os
import re
import socket
import time
import uuid

from flask import (
    Flask,
    Response,
    abort,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    url_for,
)
from werkzeug.exceptions import RequestEntityTooLarge
from werkzeug.utils import secure_filename

import database

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
UPLOAD_FOLDER = os.path.join(BASE_DIR, "uploads")
THUMBNAIL_FOLDER = os.path.join(BASE_DIR, "static", "thumbnails")

os.makedirs(UPLOAD_FOLDER, exist_ok=True)
os.makedirs(THUMBNAIL_FOLDER, exist_ok=True)

ALLOWED_EXTENSIONS = {"mp4", "webm", "mov"}
MIME_TYPES = {
    "mp4": "video/mp4",
    "webm": "video/webm",
    "mov": "video/quicktime",
}
CATEGORIES = [
    "Education",
    "Technology",
    "Entertainment",
    "Music",
    "Gaming",
    "Nature",
    "Sports",
    "General",
]

MAX_CONTENT_LENGTH = 500 * 1024 * 1024  # 500 MB max upload size
STREAM_CHUNK_SIZE = 1024 * 1024  # 1 MB per streamed chunk (keeps RAM usage low)
SERVER_PORT = int(os.environ.get("PORT", 5000))

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("STREAMNET_SECRET", "streamnet-dev-secret-change-in-prod")
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER
app.config["THUMBNAIL_FOLDER"] = THUMBNAIL_FOLDER
app.config["MAX_CONTENT_LENGTH"] = MAX_CONTENT_LENGTH

# Initialize SQLite schema on startup
database.init_db()


# ---------------------------------------------------------------------------
# Helper Functions
# ---------------------------------------------------------------------------
def allowed_file(filename):
    """Return True if the filename has an allowed video extension."""
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


def safe_file_path(folder, filename):
    """
    Resolve a filename inside `folder` and protect against path traversal.
    Returns None if the resolved path escapes the intended directory.
    """
    base = os.path.realpath(folder)
    target = os.path.realpath(os.path.join(base, os.path.basename(filename)))
    if os.path.commonpath([base, target]) != base:
        return None
    return target


def get_local_ip():
    """Detect the server's LAN IPv4 address for Wi-Fi access instructions."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        # No packets are actually sent; OS selects the outbound interface.
        sock.connect(("8.8.8.8", 80))
        ip = sock.getsockname()[0]
    except OSError:
        try:
            ip = socket.gethostbyname(socket.gethostname())
        except OSError:
            ip = "127.0.0.1"
    finally:
        sock.close()
    return ip


def format_bytes(num_bytes):
    """Format byte counts into human-readable units (B, KB, MB, GB)."""
    size = float(num_bytes or 0)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if size < 1024.0 or unit == "TB":
            return f"{size:.0f} {unit}" if unit == "B" else f"{size:.2f} {unit}"
        size /= 1024.0
    return f"{size:.2f} TB"


def format_date(iso_str):
    """Convert an ISO-8601 UTC string into a clean display date."""
    if not iso_str:
        return "Unknown"
    try:
        dt = datetime.fromisoformat(iso_str)
        return dt.strftime("%b %d, %Y")
    except ValueError:
        return iso_str


def format_datetime(iso_str):
    """Convert an ISO-8601 UTC string into a clean date + time string."""
    if not iso_str:
        return "Unknown"
    try:
        dt = datetime.fromisoformat(iso_str)
        return dt.strftime("%b %d, %Y %H:%M UTC")
    except ValueError:
        return iso_str


def generate_svg_thumbnail(title, category, target_filename):
    """
    Create a sleek, dependency-free SVG thumbnail for an uploaded video.
    Saves into static/thumbnails/<target_filename>.
    """
    palettes = {
        "Education": ("#3b82f6", "#7c3aed"),
        "Technology": ("#6366f1", "#06b6d4"),
        "Entertainment": ("#8b5cf6", "#ec4899"),
        "Music": ("#a855f7", "#3b82f6"),
        "Gaming": ("#7c3aed", "#2563eb"),
        "Nature": ("#0ea5e9", "#6366f1"),
        "Sports": ("#2563eb", "#7c3aed"),
        "General": ("#4f46e5", "#9333ea"),
    }
    c1, c2 = palettes.get(category, ("#6366f1", "#8b5cf6"))
    safe_title = html.escape((title[:36] + "…") if len(title) > 36 else title)
    safe_category = html.escape(category.upper())

    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 640 360" width="640" height="360">
  <defs>
    <linearGradient id="bg" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#0b0b0f"/>
      <stop offset="55%" stop-color="#171728"/>
      <stop offset="100%" stop-color="{c1}" stop-opacity="0.72"/>
    </linearGradient>
    <radialGradient id="glow" cx="78%" cy="22%" r="55%">
      <stop offset="0%" stop-color="{c2}" stop-opacity="0.55"/>
      <stop offset="100%" stop-color="{c2}" stop-opacity="0"/>
    </radialGradient>
  </defs>
  <rect width="640" height="360" fill="url(#bg)"/>
  <rect width="640" height="360" fill="url(#glow)"/>
  <circle cx="520" cy="70" r="110" fill="{c1}" fill-opacity="0.12"/>
  <circle cx="110" cy="310" r="95" fill="{c2}" fill-opacity="0.14"/>
  <g transform="translate(320, 156)">
    <circle cx="0" cy="0" r="38" fill="rgba(11,11,15,0.55)" stroke="rgba(255,255,255,0.28)" stroke-width="2"/>
    <polygon points="-10,-15 18,0 -10,15" fill="#ffffff"/>
  </g>
  <rect x="28" y="28" width="{max(84, len(safe_category) * 9 + 24)}" height="28" rx="14" fill="rgba(255,255,255,0.14)"/>
  <text x="40" y="47" font-family="Segoe UI, Inter, Arial, sans-serif" font-size="12" font-weight="700" letter-spacing="1.2" fill="#e5e7eb">{safe_category}</text>
  <text x="28" y="308" font-family="Segoe UI, Inter, Arial, sans-serif" font-size="24" font-weight="700" fill="#ffffff">{safe_title}</text>
  <text x="28" y="334" font-family="Segoe UI, Inter, Arial, sans-serif" font-size="13" fill="#a5b4fc">StreamNet • On-Demand HTTP Range Stream</text>
</svg>"""

    path = safe_file_path(THUMBNAIL_FOLDER, target_filename)
    if path:
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(svg)
    return target_filename


def parse_range_header(range_header, file_size):
    """
    Parse a single HTTP Byte Range header (RFC 9110).

    Supported forms:
      - bytes=start-end
      - bytes=start-
      - bytes=-suffix_length

    Returns (start, end) inclusive if valid, or None if invalid/unsatisfiable.
    """
    if file_size <= 0:
        return None

    match = re.fullmatch(r"bytes=(\d*)-(\d*)", range_header.strip())
    if not match:
        return None

    start_str, end_str = match.groups()
    if not start_str and not end_str:
        return None

    if start_str == "":
        # Suffix byte range: last N bytes
        suffix = int(end_str)
        if suffix <= 0:
            return None
        start = max(file_size - suffix, 0)
        end = file_size - 1
    else:
        start = int(start_str)
        if start >= file_size:
            return None
        if end_str == "":
            end = file_size - 1
        else:
            end = int(end_str)
            if end < start:
                return None
            end = min(end, file_size - 1)

    return start, end


def file_chunk_generator(file_path, start, length, chunk_size=STREAM_CHUNK_SIZE):
    """Yield file chunks from `start` for `length` bytes without loading the whole file."""
    with open(file_path, "rb") as video_file:
        video_file.seek(start)
        remaining = length
        while remaining > 0:
            read_size = min(chunk_size, remaining)
            data = video_file.read(read_size)
            if not data:
                break
            remaining -= len(data)
            yield data


def enrich_video(video):
    """Attach display-friendly fields and URLs to a video dictionary."""
    if not video:
        return None
    item = dict(video)
    item["file_size_formatted"] = format_bytes(item.get("file_size", 0))
    item["upload_date_formatted"] = format_date(item.get("upload_date", ""))
    item["stream_url"] = url_for("stream_video", video_id=item["id"])
    item["player_url"] = url_for("video_player", video_id=item["id"])
    if item.get("thumbnail"):
        item["thumbnail_url"] = url_for("static", filename=f"thumbnails/{item['thumbnail']}")
    else:
        item["thumbnail_url"] = ""
    return item


@app.context_processor
def inject_globals():
    """Make helper functions and common values available in all Jinja templates."""
    return {
        "format_bytes": format_bytes,
        "format_date": format_date,
        "format_datetime": format_datetime,
        "all_categories": CATEGORIES,
        "current_year": datetime.now().year,
    }


@app.errorhandler(RequestEntityTooLarge)
def handle_file_too_large(_error):
    msg = f"File is too large. Maximum allowed upload size is {format_bytes(MAX_CONTENT_LENGTH)}."
    if request.headers.get("X-Requested-With") == "XMLHttpRequest":
        return jsonify({"ok": False, "error": msg}), 413
    flash(msg, "error")
    return redirect(url_for("upload_page"))


@app.errorhandler(404)
def handle_not_found(_error):
    if request.path.startswith("/api/"):
        return jsonify({"ok": False, "error": "Resource not found."}), 404
    return render_template("base.html", not_found=True), 404


# ---------------------------------------------------------------------------
# Page Routes
# ---------------------------------------------------------------------------
@app.route("/")
def index():
    """Home page showing hero section, featured videos, and recently uploaded videos."""
    videos = [enrich_video(v) for v in database.get_videos(sort="newest")]
    featured_videos = videos[:3]
    recent_videos = videos[:8]
    stats = database.get_dashboard_stats()
    return render_template(
        "index.html",
        featured_videos=featured_videos,
        recent_videos=recent_videos,
        stats=stats,
    )


@app.route("/explore")
def explore():
    """Explore page with search, category filter, and newest/oldest sorting."""
    search = request.args.get("q", "").strip()
    category = request.args.get("category", "All").strip()
    sort = request.args.get("sort", "newest").strip().lower()
    if sort not in ("newest", "oldest"):
        sort = "newest"

    videos = [
        enrich_video(v)
        for v in database.get_videos(search=search, category=category, sort=sort)
    ]
    db_categories = database.get_categories()
    categories = sorted(set(CATEGORIES) | set(db_categories))

    return render_template(
        "explore.html",
        videos=videos,
        search=search,
        selected_category=category,
        selected_sort=sort,
        categories=categories,
    )


@app.route("/upload", methods=["GET", "POST"])
def upload_page():
    """Handle displaying the upload page and processing video uploads."""
    if request.method == "GET":
        return render_template(
            "upload.html",
            allowed_extensions=sorted(ALLOWED_EXTENSIONS),
            max_size_label=format_bytes(MAX_CONTENT_LENGTH),
        )

    is_ajax = request.headers.get("X-Requested-With") == "XMLHttpRequest"

    def respond_error(message, status=400):
        if is_ajax:
            return jsonify({"ok": False, "error": message}), status
        flash(message, "error")
        return redirect(url_for("upload_page"))

    title = request.form.get("title", "").strip()
    description = request.form.get("description", "").strip()
    category = request.form.get("category", "General").strip() or "General"
    duration = request.form.get("duration", "N/A").strip() or "N/A"
    file = request.files.get("video")

    if not title:
        return respond_error("Please enter a video title.")
    if len(title) > 120:
        return respond_error("Title must be 120 characters or fewer.")
    if category not in CATEGORIES:
        category = "General"
    if not file or file.filename == "":
        return respond_error("Please select a video file to upload.")
    if not allowed_file(file.filename):
        allowed_list = ", ".join(sorted(ext.upper() for ext in ALLOWED_EXTENSIONS))
        return respond_error(f"Invalid file format. Allowed formats: {allowed_list}.")

    original_safe = secure_filename(file.filename)
    if not original_safe or "." not in original_safe:
        return respond_error("Invalid filename.")

    ext = original_safe.rsplit(".", 1)[1].lower()
    unique_id = uuid.uuid4().hex[:12]
    stored_filename = f"{unique_id}_{original_safe}"
    save_path = safe_file_path(UPLOAD_FOLDER, stored_filename)
    if not save_path:
        return respond_error("Unsafe file path detected.", 400)

    try:
        file.save(save_path)
        file_size = os.path.getsize(save_path)
        if file_size == 0:
            os.remove(save_path)
            return respond_error("Uploaded file is empty.")

        thumb_filename = f"{unique_id}.svg"
        generate_svg_thumbnail(title, category, thumb_filename)

        video_id = database.add_video(
            title=title,
            description=description,
            category=category,
            filename=stored_filename,
            thumbnail=thumb_filename,
            file_size=file_size,
            duration=duration,
        )
        database.log_streaming_event(
            video_id=video_id,
            event_type="upload",
            bytes_sent=file_size,
            client_ip=request.remote_addr or "unknown",
            response_time_ms=0.0,
        )
    except OSError:
        if os.path.exists(save_path):
            os.remove(save_path)
        return respond_error("Failed to save the video file on the server.", 500)

    success_msg = f'"{title}" uploaded successfully!'
    if is_ajax:
        return jsonify(
            {
                "ok": True,
                "message": success_msg,
                "video_id": video_id,
                "redirect_url": url_for("video_player", video_id=video_id),
            }
        ), 201

    flash(success_msg, "success")
    return redirect(url_for("video_player", video_id=video_id))


@app.route("/video/<int:video_id>")
def video_player(video_id):
    """Render the dedicated HTML5 video player page for a given video."""
    video = database.get_video_by_id(video_id)
    if not video:
        abort(404)

    file_path = safe_file_path(UPLOAD_FOLDER, video["filename"])
    file_exists = bool(file_path and os.path.isfile(file_path))

    related = [
        enrich_video(v)
        for v in database.get_related_videos(video_id, video["category"], limit=5)
    ]
    return render_template(
        "player.html",
        video=enrich_video(video),
        related_videos=related,
        file_exists=file_exists,
    )


@app.route("/stream/<int:video_id>")
def stream_video(video_id):
    """
    Stream a video file using HTTP Range Requests for instant seeking.

    - Valid Range header  -> 206 Partial Content with Content-Range & Content-Length
    - Invalid Range       -> 416 Range Not Satisfiable
    - Missing Range       -> 200 OK full file streamed in chunks
    """
    start_time = time.perf_counter()
    client_ip = request.remote_addr or "unknown"

    video = database.get_video_by_id(video_id)
    if not video:
        abort(404)

    file_path = safe_file_path(UPLOAD_FOLDER, video["filename"])
    if not file_path or not os.path.isfile(file_path):
        abort(404)

    file_size = os.path.getsize(file_path)
    ext = video["filename"].rsplit(".", 1)[-1].lower()
    mime_type = MIME_TYPES.get(ext) or mimetypes.guess_type(file_path)[0] or "application/octet-stream"

    range_header = request.headers.get("Range")
    if range_header:
        byte_range = parse_range_header(range_header, file_size)
        if byte_range is None:
            elapsed_ms = (time.perf_counter() - start_time) * 1000
            database.log_streaming_event(
                video_id=video_id,
                event_type="invalid_416",
                bytes_sent=0,
                client_ip=client_ip,
                response_time_ms=elapsed_ms,
            )
            response = Response(status=416)
            response.headers["Content-Range"] = f"bytes */{file_size}"
            response.headers["Accept-Ranges"] = "bytes"
            return response

        start, end = byte_range
        content_length = end - start + 1
        elapsed_ms = (time.perf_counter() - start_time) * 1000

        database.log_streaming_event(
            video_id=video_id,
            event_type="partial_206",
            bytes_sent=content_length,
            client_ip=client_ip,
            response_time_ms=elapsed_ms,
        )

        response = Response(
            file_chunk_generator(file_path, start, content_length),
            status=206,
            mimetype=mime_type,
            direct_passthrough=True,
        )
        response.headers["Content-Range"] = f"bytes {start}-{end}/{file_size}"
        response.headers["Accept-Ranges"] = "bytes"
        response.headers["Content-Length"] = str(content_length)
        response.headers["Cache-Control"] = "no-cache"
        return response

    # No Range header provided -> stream the full file in chunks (HTTP 200)
    elapsed_ms = (time.perf_counter() - start_time) * 1000
    database.log_streaming_event(
        video_id=video_id,
        event_type="full_200",
        bytes_sent=file_size,
        client_ip=client_ip,
        response_time_ms=elapsed_ms,
    )

    response = Response(
        file_chunk_generator(file_path, 0, file_size),
        status=200,
        mimetype=mime_type,
        direct_passthrough=True,
    )
    response.headers["Accept-Ranges"] = "bytes"
    response.headers["Content-Length"] = str(file_size)
    response.headers["Cache-Control"] = "no-cache"
    return response


@app.route("/dashboard")
def dashboard():
    """Display real application analytics and local network access details."""
    stats = database.get_dashboard_stats()
    recent_videos = [enrich_video(v) for v in database.get_videos(sort="newest", limit=5)]
    local_ip = get_local_ip()
    network_url = f"http://{local_ip}:{SERVER_PORT}"
    return render_template(
        "dashboard.html",
        stats=stats,
        recent_videos=recent_videos,
        local_ip=local_ip,
        server_port=SERVER_PORT,
        network_url=network_url,
    )


# ---------------------------------------------------------------------------
# JSON API Routes
# ---------------------------------------------------------------------------
@app.route("/api/videos")
def api_videos():
    """Return video metadata as JSON with optional search, category, and sort."""
    search = request.args.get("q", "").strip()
    category = request.args.get("category", "All").strip()
    sort = request.args.get("sort", "newest").strip().lower()
    videos = [
        enrich_video(v)
        for v in database.get_videos(search=search, category=category, sort=sort)
    ]
    return jsonify({"count": len(videos), "videos": videos})


@app.route("/api/stats")
def api_stats():
    """Return dashboard statistics and server network info as JSON."""
    stats = database.get_dashboard_stats()
    local_ip = get_local_ip()
    stats["total_bytes_formatted"] = format_bytes(stats["total_bytes_transferred"])
    stats["total_storage_formatted"] = format_bytes(stats["total_storage_bytes"])
    stats["server_ip"] = local_ip
    stats["server_port"] = SERVER_PORT
    stats["network_url"] = f"http://{local_ip}:{SERVER_PORT}"
    stats["transport_protocol"] = "HTTP/1.1 over TCP"
    return jsonify(stats)


# ---------------------------------------------------------------------------
# Entry Point
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    local_ip = get_local_ip()
    print("=" * 60)
    print("  StreamNet - On-Demand Video Streaming Platform")
    print("=" * 60)
    print(f"  Local access   : http://127.0.0.1:{SERVER_PORT}")
    print(f"  Wi-Fi/LAN URL  : http://{local_ip}:{SERVER_PORT}")
    print("  Protocol       : HTTP/1.1 over TCP (Range Requests enabled)")
    print("=" * 60)
    # host="0.0.0.0" allows devices on the same Wi-Fi network to connect.
    # threaded=True lets multiple clients stream simultaneously.
    app.run(host="0.0.0.0", port=SERVER_PORT, debug=True, threaded=True)
