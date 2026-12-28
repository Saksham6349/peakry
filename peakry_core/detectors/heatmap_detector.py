"""YouTube 'Most Replayed' heatmap highlight detector using yt-dlp metadata."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from typing import Dict, List


class HeatmapDetector:
    """Extracts top-replayed segments directly from YouTube's heatmap metadata."""

    def __init__(self) -> None:
        self.ytdlp_cmd = [sys.executable, "-m", "yt_dlp"]
        if shutil.which("node"):
            self.ytdlp_cmd.extend(["--js-runtimes", "node"])

    def fetch_heatmap(self, url: str) -> tuple[list[dict], float]:
        """Return (heatmap_points, total_duration_seconds). Returns ([], 0.0) if unavailable."""
        cmd = [
            *self.ytdlp_cmd,
            "--dump-single-json",
            "--skip-download",
            "--no-playlist",
            str(url),
        ]
        try:
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=45)
        except subprocess.TimeoutExpired:
            return [], 0.0

        if res.returncode != 0 or not res.stdout.strip():
            return [], 0.0

        try:
            info = json.loads(res.stdout)
        except json.JSONDecodeError:
            return [], 0.0

        heatmap = info.get("heatmap") or []
        duration = float(info.get("duration") or 0.0)
        if not isinstance(heatmap, list) or not heatmap:
            return [], duration
        return heatmap, duration

    def detect_highlights(
        self,
        url: str,
        clip_duration: float = 26.0,
        top_k: int = 3,
        min_spacing: float = 45.0,
    ) -> List[Dict]:
        """Select top non-overlapping 'Most Replayed' windows from a YouTube URL."""
        heatmap, total_dur = self.fetch_heatmap(url)
        if not heatmap:
            return []

        # Sort heatmap segments by replay score descending
        ranked = sorted(
            (
                p for p in heatmap
                if isinstance(p, dict) and p.get("value") is not None
            ),
            key=lambda p: float(p.get("value", 0.0)),
            reverse=True,
        )

        selected: List[Dict] = []
        half = clip_duration / 2.0
        for pt in ranked:
            st_raw = float(pt.get("start_time", 0.0))
            en_raw = float(pt.get("end_time", st_raw))
            peak_time = round((st_raw + en_raw) / 2.0, 2)
            score = round(float(pt.get("value", 0.0)), 4)

            if any(abs(peak_time - s["peak_time"]) < min_spacing for s in selected):
                continue

            start = max(0.0, peak_time - half)
            end = start + clip_duration
            if total_dur > 0 and end > total_dur:
                end = total_dur
                start = max(0.0, end - clip_duration)

            selected.append(
                {
                    "start": round(start, 2),
                    "end": round(end, 2),
                    "duration": round(end - start, 2),
                    "peak_time": peak_time,
                    "score": score,
                    "source": "heatmap",
                    "reason": "youtube_most_replayed",
                }
            )
            if len(selected) >= top_k:
                break

        selected.sort(key=lambda h: h["start"])
        return selected
