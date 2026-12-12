import os
import re
import time
import glob
import subprocess
from flask import Flask, request, render_template, send_file, abort

app = Flask(__name__)

VIDEO_DIR = "/tmp/videos"
os.makedirs(VIDEO_DIR, exist_ok=True)

VIDEO_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{11}$")


def cleanup_old_videos(max_age_seconds=1800, max_files=3):
    """Keep disk usage small on free hosting tiers."""
    files = sorted(glob.glob(os.path.join(VIDEO_DIR, "*.mp4")), key=os.path.getmtime)
    now = time.time()
    for path in files:
        if now - os.path.getmtime(path) > max_age_seconds or len(files) > max_files:
            try:
                os.remove(path)
                files.remove(path)
            except OSError:
                pass


def fetch_video_mp4(video_id: str):
    """Download H.264 + AAC MP4 (<=720p) compatible with Chrome 42 / Vewd TV."""
    output_path = os.path.join(VIDEO_DIR, f"{video_id}.mp4")
    if os.path.exists(output_path) and os.path.getsize(output_path) > 0:
        return output_path, None

    cleanup_old_videos()

    url = f"https://www.youtube.com/watch?v={video_id}"
    # Prioritize H.264 (avc1) video + AAC (mp4a) audio in MP4 container at <=720p
    fmt = (
        "bestvideo[vcodec^=avc1][height<=720]+bestaudio[acodec^=mp4a]/"
        "best[ext=mp4][height<=720]/best[ext=mp4]/best"
    )

    cmd = [
        "yt-dlp",
        "--no-playlist",
        "--js-runtimes", "deno",
        "-f", fmt,
        "--merge-output-format", "mp4",
        "-o", output_path,
        url,
    ]

    result = subprocess.run(cmd, capture_output=True, text=True, timeout=240)
    if result.returncode != 0 or not os.path.exists(output_path):
        err_msg = (result.stderr or result.stdout or "Download failed.").strip()
        # Return last few lines so it fits nicely on a TV screen
        short_err = "\n".join(err_msg.splitlines()[-4:])
        return None, short_err

    return output_path, None


@app.route("/", methods=["GET"])
def index():
    video_id = request.args.get("v", "").strip()
    error = None
    ready = False

    if video_id:
        if not VIDEO_ID_PATTERN.match(video_id):
            error = "Invalid Video ID. Enter the 11-character code after ?v= (e.g. dQw4w9WgXcQ)."
        else:
            _, error = fetch_video_mp4(video_id)
            if not error:
                ready = True

    return render_template("index.html", video_id=video_id, ready=ready, error=error)


@app.route("/stream/<video_id>.mp4", methods=["GET"])
def stream_video(video_id):
    if not VIDEO_ID_PATTERN.match(video_id):
        abort(400)
    path = os.path.join(VIDEO_DIR, f"{video_id}.mp4")
    if not os.path.exists(path):
        abort(404)
    return send_file(path, mimetype="video/mp4", conditional=True)


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)
