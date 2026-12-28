"""
Peakry — Streamlit Web Dashboard (Deployment & Multi-User Safe)
Turn long videos or streams into clean 9:16, 16:9, or 1:1 clips using
YouTube Most Replayed heatmaps with automatic RMS audio peak fallback.
"""
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import uuid
import zipfile
from pathlib import Path

import streamlit as st

# Ensure project root is importable
sys.path.insert(0, str(Path(__file__).parent.parent))

st.set_page_config(
    page_title="Peakry — Stream to Viral Shorts Engine",
    page_icon="⚡",
    layout="wide",
    initial_sidebar_state="collapsed",
)

SESSIONS_ROOT = Path("shorts_output") / "sessions"
SESSION_TTL_SECONDS = 2 * 60 * 60  # Clean up inactive sessions after 2 hours


def _prune_old_sessions() -> None:
    if not SESSIONS_ROOT.exists():
        return
    cutoff = time.time() - SESSION_TTL_SECONDS
    for entry in SESSIONS_ROOT.iterdir():
        try:
            if entry.is_dir() and entry.stat().st_mtime < cutoff:
                shutil.rmtree(entry, ignore_errors=True)
        except OSError:
            continue


# --- Per-session isolated workspace ---
if "session_id" not in st.session_state:
    _prune_old_sessions()
    st.session_state["session_id"] = uuid.uuid4().hex[:12]

# --- Optional yt-dlp network config from Streamlit Secrets (never logged/displayed) ---
for _secret_key in ("PEAKRY_PROXY_URL", "PEAKRY_COOKIES_TXT", "PEAKRY_COOKIES_FILE"):
    if not os.environ.get(_secret_key):
        try:
            _val = st.secrets.get(_secret_key)
            if _val:
                os.environ[_secret_key] = str(_val)
        except Exception:
            pass

SESSION_OUT_DIR = SESSIONS_ROOT / st.session_state["session_id"]

# --- Custom Styling ---
st.markdown(
    """
<style>
    @import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap');

    html, body, [class*="css"] {
        font-family: 'Plus Jakarta Sans', -apple-system, BlinkMacSystemFont, sans-serif;
    }

    header[data-testid="stHeader"],
    [data-testid="stToolbar"],
    [data-testid="stSidebar"],
    [data-testid="stSidebarCollapsedControl"] {
        display: none !important;
    }

    .stApp {
        background: radial-gradient(circle at 12% 0%, rgba(124, 58, 237, 0.14), transparent 36%),
                    radial-gradient(circle at 88% 4%, rgba(236, 72, 153, 0.10), transparent 32%),
                    #0b0f19;
    }

    .block-container {
        max-width: 1220px;
        padding-top: 1.5rem;
        padding-bottom: 2.5rem;
    }

    .peakry-hero {
        display: flex;
        flex-wrap: wrap;
        align-items: center;
        justify-content: space-between;
        gap: 1rem;
        margin-bottom: 1.25rem;
    }
    .peakry-brand {
        font-size: 2.25rem;
        font-weight: 800;
        letter-spacing: -0.04em;
        line-height: 1.1;
        background: linear-gradient(95deg, #ffffff 0%, #c4b5fd 48%, #f472b6 100%);
        -webkit-background-clip: text;
        -webkit-text-fill-color: transparent;
        margin: 0;
    }
    .peakry-tagline {
        color: #94a3b8;
        font-size: 0.95rem;
        margin: 0.25rem 0 0 0;
    }
    .peakry-pills {
        display: flex;
        flex-wrap: wrap;
        gap: 0.5rem;
    }
    .peakry-pill {
        font-size: 0.78rem;
        font-weight: 600;
        color: #cbd5e1;
        background: rgba(255, 255, 255, 0.045);
        border: 1px solid rgba(255, 255, 255, 0.10);
        padding: 0.35rem 0.75rem;
        border-radius: 999px;
        white-space: nowrap;
    }

    [data-testid="stVerticalBlockBorderWrapper"] {
        background: rgba(17, 24, 39, 0.62) !important;
        border: 1px solid rgba(255, 255, 255, 0.09) !important;
        border-radius: 16px !important;
        padding: 0.35rem 0.5rem !important;
        backdrop-filter: blur(12px);
    }

    .card-title {
        font-size: 1.05rem;
        font-weight: 700;
        color: #f1f5f9;
        margin-bottom: 0.15rem;
        letter-spacing: -0.01em;
    }
    .card-sub {
        font-size: 0.83rem;
        color: #94a3b8;
        margin-bottom: 0.9rem;
    }

    .empty-state {
        border: 1.5px dashed rgba(148, 163, 184, 0.28);
        border-radius: 14px;
        padding: 2.2rem 1.4rem;
        text-align: center;
        background: rgba(255, 255, 255, 0.02);
        margin-top: 0.5rem;
    }
    .empty-icon { font-size: 2rem; margin-bottom: 0.5rem; }
    .empty-title { font-size: 1rem; font-weight: 700; color: #e2e8f0; margin-bottom: 0.35rem; }
    .empty-desc { font-size: 0.86rem; color: #94a3b8; margin-bottom: 1.1rem; }
    .empty-steps { display: flex; justify-content: center; flex-wrap: wrap; gap: 0.5rem; }
    .step-chip {
        font-size: 0.76rem;
        font-weight: 600;
        color: #c4b5fd;
        background: rgba(124, 58, 237, 0.14);
        border: 1px solid rgba(124, 58, 237, 0.28);
        border-radius: 999px;
        padding: 0.28rem 0.7rem;
    }

    .meta-row { display: flex; flex-wrap: wrap; gap: 0.45rem; margin: 0.6rem 0 0.85rem 0; }
    .meta-badge {
        font-size: 0.75rem;
        font-weight: 600;
        color: #e2e8f0;
        background: rgba(255, 255, 255, 0.06);
        border: 1px solid rgba(255, 255, 255, 0.10);
        border-radius: 8px;
        padding: 0.25rem 0.6rem;
    }

    button[kind="primary"] {
        width: 100%;
        height: 3.1em;
        border-radius: 10px !important;
        font-weight: 700 !important;
        font-size: 0.95rem !important;
        background: linear-gradient(95deg, #7c3aed 0%, #db2777 100%) !important;
        color: #ffffff !important;
        border: none !important;
        box-shadow: 0 8px 24px -8px rgba(219, 39, 119, 0.55);
        transition: transform 0.15s ease, box-shadow 0.15s ease, filter 0.15s ease;
    }
    button[kind="primary"]:hover {
        transform: translateY(-1px);
        filter: brightness(1.08);
        box-shadow: 0 12px 28px -8px rgba(124, 58, 237, 0.65);
    }

    button[kind="secondary"],
    div[data-testid="stDownloadButton"] > button {
        width: 100%;
        border-radius: 10px !important;
        font-weight: 600 !important;
        border: 1px solid rgba(255, 255, 255, 0.14) !important;
        background: rgba(255, 255, 255, 0.05) !important;
        color: #e2e8f0 !important;
        transition: background 0.15s ease, border-color 0.15s ease;
    }
    button[kind="secondary"]:hover,
    div[data-testid="stDownloadButton"] > button:hover {
        background: rgba(255, 255, 255, 0.10) !important;
        border-color: rgba(196, 181, 253, 0.45) !important;
    }

    .stTextInput input {
        border-radius: 10px !important;
        background: rgba(15, 23, 42, 0.78) !important;
        border: 1px solid rgba(255, 255, 255, 0.12) !important;
    }
    .stTextInput input:focus {
        border-color: #a78bfa !important;
        box-shadow: 0 0 0 1px #a78bfa !important;
    }

    video {
        border-radius: 12px;
        border: 1px solid rgba(255, 255, 255, 0.08);
    }
</style>
""",
    unsafe_allow_html=True,
)

# --- Hero Header ---
st.markdown(
    """
<div class="peakry-hero">
  <div>
    <h1 class="peakry-brand">⚡ Peakry</h1>
    <p class="peakry-tagline">Turn any video or stream into clean, high-energy vertical shorts in seconds.</p>
  </div>
  <div class="peakry-pills">
    <span class="peakry-pill">Most Replayed + RMS</span>
    <span class="peakry-pill">Multi-Ratio Export</span>
    <span class="peakry-pill">Clean Output</span>
  </div>
</div>
""",
    unsafe_allow_html=True,
)


@st.cache_data
def detect_gpu() -> bool:
    """Verify actual NVENC hardware encoding availability."""
    try:
        r = subprocess.run(
            ["ffmpeg", "-f", "lavfi", "-i", "nullsrc=s=64x64:d=0.1", "-c:v", "h264_nvenc", "-f", "null", "-"],
            capture_output=True,
            timeout=5,
        )
        return r.returncode == 0
    except Exception:
        return False


def _is_valid_http_url(url: str) -> bool:
    return url.startswith(("http://", "https://"))


def _build_session_zip(clip_records: list[dict]) -> bytes:
    """Cache zip bytes keyed by (path, mtime) to avoid rebuilding on every UI interaction."""
    sig = tuple((r["path"], Path(r["path"]).stat().st_mtime) for r in clip_records if Path(r["path"]).exists())
    if st.session_state.get("_zip_sig") == sig and "_zip_bytes" in st.session_state:
        return st.session_state["_zip_bytes"]
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_STORED) as zf:
        for r in clip_records:
            p = Path(r["path"])
            if p.exists():
                zf.write(p, arcname=p.name)
    data = buf.getvalue()
    st.session_state["_zip_sig"] = sig
    st.session_state["_zip_bytes"] = data
    return data


def _read_clip_bytes(clip_path: Path) -> bytes:
    """Cache single-clip download bytes keyed by (path, mtime)."""
    key = (str(clip_path), clip_path.stat().st_mtime)
    if st.session_state.get("_dl_key") == key and "_dl_bytes" in st.session_state:
        return st.session_state["_dl_bytes"]
    data = clip_path.read_bytes()
    st.session_state["_dl_key"] = key
    st.session_state["_dl_bytes"] = data
    return data


use_gpu = detect_gpu()

# ===================== TOP CONFIGURATION BAR =====================
with st.container(border=True):
    cfg1, cfg2, cfg3, cfg4, cfg5, cfg6 = st.columns([1.25, 1.05, 0.58, 0.72, 0.62, 0.62], gap="small")
    with cfg1:
        layout_style = st.selectbox(
            "Layout",
            ["blur_background", "streamer_split", "center_crop"],
            format_func=lambda x: {
                "blur_background": "Blurred Background",
                "streamer_split": "Streamer Split",
                "center_crop": "Full Screen Crop",
            }[x],
        )
    with cfg2:
        detection_mode = st.selectbox(
            "Detection Mode",
            ["auto", "heatmap", "audio"],
            index=0,
            format_func=lambda x: {
                "auto": "Auto (Replayed → Audio)",
                "heatmap": "Most Replayed (YouTube)",
                "audio": "Audio Energy (RMS)",
            }[x],
        )
    with cfg3:
        aspect_ratio = st.selectbox("Ratio", ["9:16", "16:9", "1:1"], index=0)
    with cfg4:
        scan_label = st.selectbox(
            "Scan Range",
            ["First 10 min", "First 30 min", "Full video"],
            index=0,
        )
        scan_duration = {"First 10 min": 600, "First 30 min": 1800, "Full video": None}[scan_label]
    with cfg5:
        clip_dur = st.slider("Duration (s)", min_value=15, max_value=30, value=26)
    with cfg6:
        target_clips = st.slider("Clips", min_value=1, max_value=20, value=3)

# ===================== MAIN CONTENT =====================
col1, col2 = st.columns([1.08, 0.92], gap="large")

with col1:
    with st.container(border=True):
        st.markdown(
            '<div class="card-title">1. Source & Generation</div>'
            '<div class="card-sub">Upload a video (most reliable on cloud) or paste a YouTube / Twitch URL.</div>',
            unsafe_allow_html=True,
        )

        source_type = st.radio(
            "Media Source",
            ["Upload Video File", "Online Video URL"],
            horizontal=True,
            label_visibility="collapsed",
        )

        source_input = ""
        uploaded_file = None
        if source_type == "Online Video URL":
            source_input = st.text_input(
                "Video or Stream URL",
                placeholder="https://www.youtube.com/watch?v=... or any supported platform",
            ).strip()
        else:
            uploaded_file = st.file_uploader(
                "Upload a video file",
                type=["mp4", "mkv", "mov", "webm"],
                help="Uploaded files stay isolated inside your session and are auto-cleaned after inactivity.",
            )

        enable_subtitles = st.toggle(
            "Add clean subtitles (optional)",
            value=False,
            help="Off by default for pure, clean clips. Enable to burn in minimal Whisper captions without title overlays.",
        )

        st.write("")
        start_generation = st.button("🚀 Detect Peaks & Generate Shorts", type="primary")

        if start_generation:
            resolved_source = ""
            if source_type == "Online Video URL":
                if not _is_valid_http_url(source_input):
                    st.error("⚠️ Please enter a valid `http://` or `https://` video URL.")
                else:
                    resolved_source = source_input
            else:
                if uploaded_file is None:
                    st.error("⚠️ Please upload a video file first.")
                else:
                    upload_dir = SESSION_OUT_DIR / "_uploads"
                    upload_dir.mkdir(parents=True, exist_ok=True)
                    safe_name = re.sub(r"[^a-zA-Z0-9._-]+", "_", uploaded_file.name)
                    dest_upload = upload_dir / safe_name
                    dest_upload.write_bytes(uploaded_file.getbuffer())
                    resolved_source = str(dest_upload)

            if resolved_source:
                st.divider()
                progress_bar = st.progress(0, text="Initializing pipeline...")
                status_box = st.status("Analyzing media...", expanded=True)

                try:
                    SESSION_OUT_DIR.mkdir(parents=True, exist_ok=True)

                    highlights = []
                    used_source = "audio"
                    is_url = _is_valid_http_url(resolved_source)

                    if is_url and detection_mode in ("auto", "heatmap"):
                        status_box.write("🔥 **Phase 1:** Checking YouTube **Most Replayed** heatmap...")
                        progress_bar.progress(20, text="Checking Most Replayed heatmap...")
                        from peakry_core.detectors.heatmap_detector import HeatmapDetector

                        highlights = HeatmapDetector().detect_highlights(
                            resolved_source,
                            clip_duration=clip_dur,
                            top_k=target_clips,
                        )
                        if highlights:
                            used_source = "heatmap"
                            status_box.write(f"🔥 Found **{len(highlights)} Most Replayed** peak moment(s)!")
                        elif detection_mode == "heatmap":
                            raise RuntimeError(
                                "No YouTube 'Most Replayed' heatmap is available for this video yet. "
                                "Switch Detection Mode to 'Auto (Replayed → Audio)' or 'Audio Energy (RMS)'."
                            )
                        else:
                            status_box.write("ℹ️ No Most Replayed heatmap found — falling back to **Audio Energy (RMS)**...")

                    if not highlights:
                        status_box.write("🔍 **Phase 1:** Scanning audio for excitement peaks (RMS energy analysis)...")
                        progress_bar.progress(25, text="Detecting audio energy peaks...")
                        from peakry_core.detectors.audio_detector import AudioEnergyDetector

                        highlights = AudioEnergyDetector().detect_highlights(
                            resolved_source,
                            clip_duration=clip_dur,
                            top_k=target_clips,
                            probe_duration=scan_duration,
                        )
                        used_source = "audio"

                    label_src = "Most Replayed" if used_source == "heatmap" else "Audio Energy"
                    status_box.write(f"🎯 **Selected {len(highlights)} moment(s) via {label_src}:**")
                    for i, h in enumerate(highlights, 1):
                        status_box.write(
                            f"  • Highlight #{i}: `{h['start']}s` → `{h['end']}s` "
                            f"(peak at {h['peak_time']}s, score {h['score']})"
                        )

                    # Unique prefix per run prevents overwriting clips from earlier runs in the same session
                    run_tag = uuid.uuid4().hex[:6]
                    prefix = f"peakry_{run_tag}"

                    progress_bar.progress(50, text=f"Rendering {len(highlights)} clip(s)...")
                    status_box.write(f"🎬 **Phase 2:** Cutting highlights & rendering clean {aspect_ratio} clips...")

                    with tempfile.NamedTemporaryFile(
                        mode="w", suffix=".json", delete=False, encoding="utf-8"
                    ) as hf:
                        json.dump(highlights, hf)
                        highlights_json_path = hf.name

                    try:
                        cmd = [
                            sys.executable, "peakry.py",
                            "--source", resolved_source,
                            "--out", str(SESSION_OUT_DIR),
                            "--prefix", prefix,
                            "--clips", str(target_clips),
                            "--duration", str(clip_dur),
                            "--layout", layout_style,
                            "--aspect-ratio", aspect_ratio,
                            "--highlights-file", highlights_json_path,
                        ]
                        if not use_gpu:
                            cmd.append("--cpu")
                        if enable_subtitles:
                            cmd.append("--subtitles")

                        proc = subprocess.Popen(
                            cmd,
                            stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT,
                            text=True,
                            bufsize=1,
                        )
                        output_lines = []
                        if proc.stdout is not None:
                            for line in proc.stdout:
                                output_lines.append(line)
                                if line.startswith("CLIP_PROGRESS:"):
                                    parts = line.strip().split(":", 1)[1].split("/")
                                    cur_i, tot_i = int(parts[0]), max(1, int(parts[1]))
                                    pct = 50 + int((cur_i - 1) / tot_i * 45)
                                    progress_bar.progress(pct, text=f"Rendering clip {cur_i}/{tot_i}...")
                                    status_box.write(f"🎞️ Rendering **Clip {cur_i}/{tot_i}**...")
                        proc.wait(timeout=600)
                        res = subprocess.CompletedProcess(
                            cmd, proc.returncode, stdout="".join(output_lines), stderr=""
                        )
                    finally:
                        Path(highlights_json_path).unlink(missing_ok=True)

                    if res.returncode == 0:
                        records = list(st.session_state.get("clip_records", []))
                        added = 0
                        for idx, h in enumerate(highlights, 1):
                            clip_path = SESSION_OUT_DIR / f"{prefix}_{idx:02d}.mp4"
                            if clip_path.exists() and clip_path.stat().st_size > 0:
                                records.append(
                                    {
                                        "path": str(clip_path),
                                        "source": resolved_source,
                                        "layout": layout_style,
                                        "aspect_ratio": aspect_ratio,
                                        "subtitles": enable_subtitles,
                                        "detection_source": label_src,
                                        "highlight": dict(h),
                                    }
                                )
                                added += 1
                        st.session_state["clip_records"] = records
                        st.session_state["last_detection_source"] = label_src
                        st.session_state["last_highlights"] = highlights
                        progress_bar.progress(100, text="Done!")
                        status_box.update(label="✅ Generation Complete", state="complete", expanded=False)
                        st.success(f"🎉 Generated {added} clip(s)!")
                        st.rerun()
                    else:
                        progress_bar.progress(100, text="Failed")
                        status_box.update(label="❌ Generation Failed", state="error")
                        st.error(f"Render error details:\n{(res.stdout or '')[-800:]}")

                except Exception as e:
                    progress_bar.progress(100, text="Error")
                    status_box.update(label="❌ Generation Failed", state="error")
                    st.error(f"Error: {e}")

with col2:
    with st.container(border=True):
        clip_records = [
            r for r in st.session_state.get("clip_records", [])
            if Path(r["path"]).exists()
        ]
        st.session_state["clip_records"] = clip_records

        hdr_l, hdr_r = st.columns([3, 1.1])
        with hdr_l:
            st.markdown(
                f'<div class="card-title">2. Output Library</div>'
                f'<div class="card-sub">{len(clip_records)} clip(s) generated in this session.</div>',
                unsafe_allow_html=True,
            )
        with hdr_r:
            if clip_records and st.button("Clear list", type="secondary"):
                st.session_state["clip_records"] = []
                st.session_state.pop("last_highlights", None)
                st.session_state.pop("_zip_sig", None)
                st.session_state.pop("_zip_bytes", None)
                st.session_state.pop("_dl_key", None)
                st.session_state.pop("_dl_bytes", None)
                st.rerun()

        if clip_records:
            selected_idx = st.selectbox(
                "Choose a clip to preview",
                range(len(clip_records)),
                format_func=lambda i: Path(clip_records[i]["path"]).name,
                label_visibility="collapsed",
            )
            record = clip_records[selected_idx]
            selected_clip = Path(record["path"])

            if selected_clip.exists():
                st.video(str(selected_clip))
                size_mb = round(selected_clip.stat().st_size / (1024 * 1024), 2)
                active_ar = record["aspect_ratio"]
                res_label = {"9:16": "1080×1920", "16:9": "1920×1080", "1:1": "1080×1080"}.get(active_ar, "1080×1920")
                st.markdown(
                    f'<div class="meta-row">'
                    f'<span class="meta-badge">📄 {selected_clip.name}</span>'
                    f'<span class="meta-badge">💾 {size_mb} MB</span>'
                    f'<span class="meta-badge">📐 {res_label} ({active_ar})</span>'
                    f'<span class="meta-badge">🎯 {record.get("detection_source", "Audio")}</span>'
                    f'</div>',
                    unsafe_allow_html=True,
                )

                # Custom Clip Naming
                rn_l, rn_r = st.columns([2.6, 1], gap="small")
                with rn_l:
                    new_stem = st.text_input(
                        "Clip filename",
                        value=selected_clip.stem,
                        key=f"rename_{selected_clip.name}",
                        label_visibility="collapsed",
                        placeholder="Custom clip name (without .mp4)",
                    )
                with rn_r:
                    if st.button("✏️ Rename", type="secondary"):
                        safe_stem = re.sub(r"[^a-zA-Z0-9_-]+", "_", new_stem.strip()).strip("_")
                        if not safe_stem:
                            st.warning("Enter a valid filename (letters, numbers, _ or -).")
                        else:
                            new_path = selected_clip.with_name(f"{safe_stem}.mp4")
                            if new_path != selected_clip:
                                if new_path.exists():
                                    st.warning(f"`{new_path.name}` already exists.")
                                else:
                                    selected_clip.rename(new_path)
                                    record["path"] = str(new_path)
                                    st.rerun()

                # Cached browser-native downloads
                dl_l, dl_r = st.columns(2, gap="small")
                with dl_l:
                    st.download_button(
                        label="⬇️ Download Short (.mp4)",
                        data=_read_clip_bytes(selected_clip),
                        file_name=selected_clip.name,
                        mime="video/mp4",
                    )
                with dl_r:
                    st.download_button(
                        label="📦 Download All (.zip)",
                        data=_build_session_zip(clip_records),
                        file_name="peakry_shorts.zip",
                        mime="application/zip",
                    )

                # Per-clip Manual Trim / Re-cut (always matched to this exact clip's metadata)
                cur_h = record["highlight"]
                with st.expander("✂️ Trim / Adjust Timing"):
                    tr_l, tr_r = st.columns(2, gap="small")
                    with tr_l:
                        trim_start = st.number_input(
                            "Start (sec)", min_value=0.0, value=float(cur_h["start"]), step=1.0,
                            key=f"trim_s_{selected_clip.name}",
                        )
                    with tr_r:
                        trim_end = st.number_input(
                            "End (sec)", min_value=float(trim_start) + 1.0,
                            value=max(float(cur_h["end"]), float(trim_start) + 1.0), step=1.0,
                            key=f"trim_e_{selected_clip.name}",
                        )
                    if st.button("🔁 Re-cut This Clip", type="secondary", key=f"recut_{selected_clip.name}"):
                        trim_dur = round(float(trim_end) - float(trim_start), 2)
                        trim_h = {
                            "start": float(trim_start),
                            "end": float(trim_end),
                            "duration": trim_dur,
                            "peak_time": cur_h.get("peak_time", float(trim_start)),
                            "score": cur_h.get("score", 1.0),
                            "source": cur_h.get("source", "manual"),
                            "reason": "manual_trim",
                        }
                        with st.spinner(f"Re-cutting ({trim_start}s → {trim_end}s)..."):
                            with tempfile.NamedTemporaryFile(
                                mode="w", suffix=".json", delete=False, encoding="utf-8"
                            ) as tf:
                                json.dump([trim_h], tf)
                                trim_json = tf.name
                            tmp_out = Path(tempfile.mkdtemp(prefix="peakry_trim_"))
                            try:
                                rc_cmd = [
                                    sys.executable, "peakry.py",
                                    "--source", record["source"],
                                    "--out", str(tmp_out),
                                    "--prefix", "trim",
                                    "--clips", "1",
                                    "--duration", str(trim_dur),
                                    "--layout", record["layout"],
                                    "--aspect-ratio", record["aspect_ratio"],
                                    "--highlights-file", trim_json,
                                ]
                                if not use_gpu:
                                    rc_cmd.append("--cpu")
                                if record.get("subtitles"):
                                    rc_cmd.append("--subtitles")
                                rc_res = subprocess.run(rc_cmd, capture_output=True, text=True, timeout=300)
                                rendered = tmp_out / "trim_01.mp4"
                                if rc_res.returncode == 0 and rendered.exists():
                                    shutil.move(str(rendered), str(selected_clip))
                                    record["highlight"] = trim_h
                                    st.success(f"✅ Re-cut saved ({trim_start}s → {trim_end}s)!")
                                    st.rerun()
                                else:
                                    st.error(f"Re-cut failed: {(rc_res.stderr or rc_res.stdout)[-300:]}")
                            finally:
                                Path(trim_json).unlink(missing_ok=True)
                                shutil.rmtree(tmp_out, ignore_errors=True)

                last_highlights = st.session_state.get("last_highlights", [])
                if last_highlights:
                    src_tag = st.session_state.get("last_detection_source", "Audio Energy")
                    with st.expander(f"📊 Peak Score Chart ({src_tag})"):
                        chart_data = {
                            f"#{i} ({h['peak_time']}s)": h["score"]
                            for i, h in enumerate(last_highlights, 1)
                        }
                        st.bar_chart(chart_data)
        else:
            st.markdown(
                """
<div class="empty-state">
  <div class="empty-icon">🎬</div>
  <div class="empty-title">No clips yet</div>
  <div class="empty-desc">Your freshly generated shorts will appear here for instant preview & download.</div>
  <div class="empty-steps">
    <span class="step-chip">1. Upload or paste link</span>
    <span class="step-chip">2. Pick mode & ratio</span>
    <span class="step-chip">3. Generate</span>
  </div>
</div>
""",
                unsafe_allow_html=True,
            )
