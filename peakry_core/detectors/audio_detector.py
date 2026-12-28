import os
import subprocess
import tempfile
import sys
import numpy as np
import scipy.signal
import soundfile as sf
from pathlib import Path
from typing import List, Dict, Union

class AudioEnergyDetector:
    """
    High-precision audio highlight detector.
    Analyzes decibel spikes, screams, and reaction peaks using RMS energy
    and prominence-based peak detection with scipy and librosa.
    Supports both local media files and live online streams (YouTube/Twitch).
    """
    def __init__(self, sample_rate: int = 16000, frame_length_sec: float = 0.5, hop_length_sec: float = 0.25):
        self.sample_rate = sample_rate
        self.frame_length = int(sample_rate * frame_length_sec)
        self.hop_length = int(sample_rate * hop_length_sec)
        
        # Invoke yt-dlp as a Python module to avoid uv trampoline script-path errors on Windows
        import shutil
        self.ytdlp_cmd = [sys.executable, "-m", "yt_dlp"]
        if shutil.which("node"):
            self.ytdlp_cmd.extend(["--js-runtimes", "node"])

    def resolve_stream_audio_url(self, url: str) -> str:
        """Resolves raw direct audio stream URL from YouTube/Twitch via yt-dlp."""
        attempts = [
            [],
            ["--extractor-args", "youtube:player_client=android_vr"],
            ["--extractor-args", "youtube:player_client=mweb"],
        ]
        last_err = ""
        for extra_args in attempts:
            cmd = [
                *self.ytdlp_cmd,
                *extra_args,
                "-g",
                "-f", "worstaudio[protocol=https][ext=m4a]/worstaudio[protocol=https]/worstaudio/ba/b",
                "--no-playlist",
                str(url),
            ]
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
            if res.returncode == 0:
                lines = [l.strip() for l in res.stdout.splitlines() if l.strip().startswith("http")]
                if lines:
                    return lines[-1]
            last_err = res.stderr[-300:] if res.stderr else last_err
        raise RuntimeError(f"Failed to resolve audio stream from online URL: {url}\n{last_err}")

    def extract_audio_track(self, source: Union[str, Path], duration: float = None, offset: float = 0.0) -> str:
        """Extracts mono 16kHz audio from a local video or online stream."""
        tmp_wav = tempfile.NamedTemporaryFile(suffix=".wav", delete=False)
        tmp_wav.close()

        source_str = str(source)
        if source_str.startswith("http://") or source_str.startswith("https://"):
            probe_dur = int(duration or 600)
            fast_err = ""
            # 1. Fast path: resolve direct lowest-bitrate audio URL and stream only probe_dur via ffmpeg
            try:
                input_target = self.resolve_stream_audio_url(source_str)
                is_hls = ".m3u8" in input_target or "hls_playlist" in input_target
                ffmpeg_cmd = [
                    "ffmpeg", "-ss", str(offset),
                    "-user_agent", "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
                ]
                if not is_hls:
                    ffmpeg_cmd.extend(["-reconnect", "1", "-reconnect_streamed", "1", "-reconnect_delay_max", "5"])
                ffmpeg_cmd.extend([
                    "-t", str(probe_dur),
                    "-i", input_target,
                    "-vn", "-ac", "1", "-ar", str(self.sample_rate),
                    "-f", "wav", tmp_wav.name, "-y"
                ])
                res_fast = subprocess.run(ffmpeg_cmd, capture_output=True, text=True, timeout=90)
                if res_fast.returncode == 0 and os.path.exists(tmp_wav.name) and os.path.getsize(tmp_wav.name) > 1000:
                    return tmp_wav.name
                fast_err = res_fast.stderr[-300:] if res_fast.stderr else "ffmpeg fast stream failed"
            except Exception as e:
                fast_err = str(e)

            # 2. Fallback: direct yt-dlp low-bitrate audio download (tries default then android_vr client)
            err_detail = fast_err
            for extra_args in ([], ["--extractor-args", "youtube:player_client=android_vr"]):
                cmd = [
                    *self.ytdlp_cmd,
                    *extra_args,
                    "-f", "worstaudio[protocol=https][ext=m4a]/worstaudio[protocol=https]/worstaudio/ba/b",
                    "--no-playlist",
                    "-x",
                    "--audio-format", "wav",
                    "--postprocessor-args", f"ExtractAudio:-ac 1 -ar {self.sample_rate}",
                    "-o", tmp_wav.name,
                    "--force-overwrites",
                    source_str,
                ]
                try:
                    res = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
                    if res.returncode == 0 and os.path.exists(tmp_wav.name) and os.path.getsize(tmp_wav.name) > 1000:
                        return tmp_wav.name
                    err_detail = res.stderr[-300:] if res.stderr else err_detail
                except subprocess.TimeoutExpired:
                    err_detail = f"Audio download timed out ({err_detail})"

            if "403" in err_detail or "Forbidden" in err_detail:
                raise RuntimeError(
                    "YouTube blocked this server's IP (HTTP 403). "
                    "Switch to the 'Upload Video File' option above to upload the video directly — it works reliably every time."
                )
            if "timed out" in err_detail.lower():
                raise RuntimeError(
                    "Audio extraction timed out on this stream (common on long YouTube livestreams on cloud hosting). "
                    "Try a shorter video or use the 'Upload Video File' option above."
                )
            raise RuntimeError(f"Failed to extract audio from {source_str}: {err_detail}")
        else:
            # Local video file
            cmd = ["ffmpeg", "-ss", str(offset)]
            if duration:
                cmd.extend(["-t", str(duration)])
            cmd.extend([
                "-i", source_str,
                "-vn", "-ac", "1", "-ar", str(self.sample_rate),
                "-f", "wav", tmp_wav.name, "-y"
            ])
            try:
                res = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
            except subprocess.TimeoutExpired:
                raise RuntimeError(f"FFmpeg timed out extracting audio from local file {source}")
            if res.returncode != 0 or not os.path.exists(tmp_wav.name) or os.path.getsize(tmp_wav.name) < 100:
                err = res.stderr[-250:] if res.stderr else "No audio stream found"
                raise RuntimeError(f"Could not extract audio from local file {source} (make sure the video has an audio track): {err}")
            return tmp_wav.name

    def detect_highlights(
        self,
        media_path: Union[str, Path],
        clip_duration: float = 26.0,
        top_k: int = 5,
        min_spacing: float = 45.0,
        probe_duration: float = None
    ) -> List[Dict]:
        """
        Scans media for the loudest excitement/scream moments.
        Returns top_k non-overlapping clip intervals formatted for short generation.
        """
        temp_wav = None
        try:
            # If not a raw wav file, extract audio
            if not str(media_path).lower().endswith(".wav"):
                temp_wav = self.extract_audio_track(media_path, duration=probe_duration)
                audio_file = temp_wav
            else:
                audio_file = str(media_path)

            data, sr = sf.read(audio_file)
            if len(data.shape) > 1:
                data = np.mean(data, axis=1)

            total_seconds = len(data) / sr
            if total_seconds < clip_duration:
                return [{
                    "start": 0.0,
                    "end": total_seconds,
                    "duration": total_seconds,
                    "peak_time": total_seconds / 2.0,
                    "score": 1.0,
                    "reason": "full_audio_fallback"
                }]

            # Fast vectorized sliding-window Root Mean Square (RMS) energy in O(N)
            frame_len = int(sr * 0.5)
            hop_len = int(sr * 0.1)  # 10 evaluations per second (0.1s resolution)
            
            squared = np.square(data, dtype=np.float32)
            cs = np.cumsum(np.insert(squared, 0, 0), dtype=np.float64)
            starts = np.arange(0, len(data) - frame_len + 1, hop_len)
            rms = np.sqrt(np.maximum((cs[starts + frame_len] - cs[starts]) / frame_len, 1e-10)).astype(np.float32)

            # Convert to Decibels relative to peak
            max_rms = float(np.max(rms)) if np.max(rms) > 0 else 1e-6
            rms_db = 20.0 * np.log10(np.maximum(rms / max_rms, 1e-5))

            # Detect prominent peaks (screams, sudden bursts)
            fps_effective = sr / hop_len  # 10 frames per second
            min_dist_samples = int(fps_effective * min_spacing)
            prominence_threshold = 6.0  # At least 6 dB above local floor

            peaks, properties = scipy.signal.find_peaks(
                rms_db,
                distance=max(1, min_dist_samples),
                prominence=prominence_threshold
            )

            # If not enough prominent peaks, relax threshold
            if len(peaks) < top_k:
                peaks, properties = scipy.signal.find_peaks(
                    rms_db,
                    distance=max(1, min_dist_samples),
                    prominence=3.0
                )

            candidates = []
            if len(peaks) > 0:
                for idx in peaks:
                    peak_time = round(float(idx / fps_effective), 2)
                    score = round(float(rms_db[idx]), 2)
                    candidates.append((peak_time, score))
            else:
                # Fallback: step through stream
                step = total_seconds / (top_k + 1)
                for i in range(1, top_k + 1):
                    t = round(i * step, 2)
                    candidates.append((t, -10.0))

            # Sort by peak intensity descending
            candidates.sort(key=lambda x: x[1], reverse=True)

            selected_clips = []
            used_intervals = []

            for peak_time, score in candidates:
                if len(selected_clips) >= top_k:
                    break

                # Place clip window: start ~4 seconds before peak for hook/context
                start = max(0.0, peak_time - 4.0)
                end = min(total_seconds, start + clip_duration)
                if end - start < clip_duration:
                    start = max(0.0, end - clip_duration)

                # Ensure minimum spacing from already selected clips
                overlaps = False
                for u_start, u_end in used_intervals:
                    if not (end < u_start - 10.0 or start > u_end + 10.0):
                        overlaps = True
                        break

                if not overlaps:
                    selected_clips.append({
                        "start": round(start, 2),
                        "end": round(end, 2),
                        "duration": round(end - start, 2),
                        "peak_time": round(peak_time, 2),
                        "score": round(1.0 + (score / 40.0), 2),
                        "source": "audio",
                        "reason": "audio_energy_scream_peak"
                    })
                    used_intervals.append((start, end))

            # Sort chronologically for nice rendering
            selected_clips.sort(key=lambda x: x["start"])
            return selected_clips

        finally:
            if temp_wav and os.path.exists(temp_wav):
                try:
                    os.remove(temp_wav)
                except Exception:
                    pass
