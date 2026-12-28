"""Unit tests for Peakry core detectors and video renderer."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock, patch

import numpy as np
import soundfile as sf

from peakry_core.detectors.audio_detector import AudioEnergyDetector
from peakry_core.detectors.heatmap_detector import HeatmapDetector
from peakry_core.renderers.video_renderer import VideoRenderer


def test_audio_detector_finds_loud_spike(tmp_path: Path) -> None:
    sr = 16000
    duration = 120
    rng = np.random.default_rng(42)
    audio = rng.normal(0, 0.01, sr * duration).astype(np.float32)
    # Inject a loud excitement burst around 40s and 95s
    audio[sr * 40 : sr * 42] = 0.85
    audio[sr * 95 : sr * 97] = 0.90

    wav_path = tmp_path / "sample.WAV"  # uppercase tests case-insensitive check
    sf.write(wav_path, audio, sr)

    highlights = AudioEnergyDetector().detect_highlights(
        wav_path, clip_duration=20.0, top_k=2, min_spacing=30.0
    )

    assert len(highlights) == 2
    assert highlights[0]["source"] == "audio"
    assert highlights[0]["reason"] == "audio_energy_scream_peak"
    assert highlights[0]["start"] < highlights[1]["start"]
    assert 30.0 <= highlights[0]["peak_time"] <= 48.0
    assert 85.0 <= highlights[1]["peak_time"] <= 105.0


def test_audio_detector_short_clip_fallback(tmp_path: Path) -> None:
    sr = 16000
    wav_path = tmp_path / "short.wav"
    sf.write(wav_path, np.zeros(sr * 5, dtype=np.float32), sr)

    highlights = AudioEnergyDetector().detect_highlights(wav_path, clip_duration=20.0, top_k=3)
    assert len(highlights) == 1
    assert highlights[0]["start"] == 0.0
    assert highlights[0]["duration"] == 5.0


def test_heatmap_detector_ranks_and_spaces_peaks() -> None:
    fake_payload = {
        "duration": 300,
        "heatmap": [
            {"start_time": 10.0, "end_time": 15.0, "value": 0.4},
            {"start_time": 60.0, "end_time": 65.0, "value": 1.0},
            {"start_time": 65.0, "end_time": 70.0, "value": 0.95},  # too close to 62.5s
            {"start_time": 200.0, "end_time": 205.0, "value": 0.85},
        ],
    }
    mock_res = MagicMock(returncode=0, stdout=json.dumps(fake_payload), stderr="")

    with patch("subprocess.run", return_value=mock_res):
        highlights = HeatmapDetector().detect_highlights(
            "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
            clip_duration=26.0,
            top_k=2,
            min_spacing=45.0,
        )

    assert len(highlights) == 2
    assert highlights[0]["source"] == "heatmap"
    assert highlights[0]["reason"] == "youtube_most_replayed"
    assert highlights[0]["score"] == 1.0
    assert highlights[1]["score"] == 0.85


def test_heatmap_detector_returns_empty_when_missing() -> None:
    mock_res = MagicMock(returncode=0, stdout=json.dumps({"duration": 100, "heatmap": None}), stderr="")
    with patch("subprocess.run", return_value=mock_res):
        assert HeatmapDetector().detect_highlights("https://youtu.be/example") == []


def test_video_renderer_filters_are_safe_across_ratios() -> None:
    f_916_crop = VideoRenderer.build_filter_complex("center_crop", "9:16")
    assert "force_original_aspect_ratio=increase" in f_916_crop
    assert "crop=1080:1920" in f_916_crop

    f_split = VideoRenderer.build_filter_complex("streamer_split", "9:16")
    assert "iw*" in f_split and "ih*" in f_split

    f_169 = VideoRenderer.build_filter_complex("blur_background", "16:9")
    assert "1920:1080" in f_169

    f_11 = VideoRenderer.build_filter_complex("blur_background", "1:1")
    assert "1080:1080" in f_11


def test_ytdlp_base_cmd_supports_proxy_and_temp_cookies(monkeypatch) -> None:
    from peakry_core.ytdlp_utils import ytdlp_base_cmd

    monkeypatch.setenv("PEAKRY_PROXY_URL", "http://proxy.example.com:8080")
    monkeypatch.setenv("PEAKRY_COOKIES_TXT", "# Netscape HTTP Cookie File\n")
    monkeypatch.delenv("PEAKRY_COOKIES_FILE", raising=False)

    cookie_path = None
    with ytdlp_base_cmd() as cmd:
        assert "--proxy" in cmd
        assert "http://proxy.example.com:8080" in cmd
        assert "--cookies" in cmd
        cookie_path = Path(cmd[cmd.index("--cookies") + 1])
        assert cookie_path.exists()

    assert cookie_path is not None and not cookie_path.exists()

