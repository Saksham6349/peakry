import os
import subprocess
from pathlib import Path

class VideoRenderer:
    """
    Hardware-accelerated 1080x1920 60fps vertical short compositor.
    Supports multiple layout modes (Streamer Split, Blurred Background, Center Crop)
    and leverages NVIDIA NVENC GPU acceleration with CPU fallback.
    """
    def __init__(self, use_gpu: bool = True):
        self.use_gpu = use_gpu

    def render_short(
        self,
        raw_video: str,
        ass_subtitles: str | None = None,
        output_path: str = "",
        duration: float = 26.0,
        layout_mode: str = "streamer_split",
        aspect_ratio: str = "9:16",
    ) -> bool:
        ass_suffix = ""
        if ass_subtitles:
            try:
                rel = os.path.relpath(ass_subtitles, os.getcwd())
                ass_escaped = rel.replace("\\", "/")
            except Exception:
                ass_escaped = str(Path(ass_subtitles).resolve()).replace("\\", "/").replace(":", r"\:")
            ass_suffix = f",ass='{ass_escaped}'"
        
        # Select output resolution & layout compositor filter
        if aspect_ratio == "16:9":
            if layout_mode == "blur_background":
                filter_complex = (
                    f"[0:v]split=2[bg][fg];"
                    f"[bg]scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080,boxblur=25:5[bg_blur];"
                    f"[fg]scale=1920:1080:force_original_aspect_ratio=decrease[fg_scaled];"
                    f"[bg_blur][fg_scaled]overlay=(W-w)/2:(H-h)/2{ass_suffix}"
                )
            else:
                filter_complex = (
                    f"[0:v]scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080{ass_suffix}"
                )
        elif aspect_ratio == "1:1":
            if layout_mode == "blur_background":
                filter_complex = (
                    f"[0:v]split=2[bg][fg];"
                    f"[bg]scale=1080:1080:force_original_aspect_ratio=increase,crop=1080:1080,boxblur=25:5[bg_blur];"
                    f"[fg]scale=1080:-1[fg_scaled];"
                    f"[bg_blur][fg_scaled]overlay=(W-w)/2:(H-h)/2{ass_suffix}"
                )
            else:
                filter_complex = (
                    f"[0:v]scale=1080:1080:force_original_aspect_ratio=increase,crop=1080:1080{ass_suffix}"
                )
        elif layout_mode == "streamer_split":
            # Facecam (top) + Gameplay (bottom)
            filter_complex = (
                f"[0:v]split=2[cam][game];"
                f"[cam]crop=370:236:18:464,scale=1080:720:force_original_aspect_ratio=increase,crop=1080:720[top];"
                f"[game]crop=1080:1080:420:0,scale=1080:1200:force_original_aspect_ratio=increase,crop=1080:1200[bot];"
                f"[top][bot]vstack{ass_suffix}"
            )
        elif layout_mode == "blur_background":
            # Universal for podcasts, sports, and movies: 16:9 centered on blurred zoomed 9:16 background
            filter_complex = (
                f"[0:v]split=2[bg][fg];"
                f"[bg]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,boxblur=25:5[bg_blur];"
                f"[fg]scale=1080:-1[fg_scaled];"
                f"[bg_blur][fg_scaled]overlay=(W-w)/2:(H-h)/2{ass_suffix}"
            )
        elif layout_mode == "center_crop":
            # Direct 9:16 center crop to fill the full vertical screen
            filter_complex = (
                f"[0:v]scale=-1:1920,crop=1080:1920{ass_suffix}"
            )
        else:
            filter_complex = f"[0:v]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920{ass_suffix}"

        if self.use_gpu:
            cmd = [
                "ffmpeg", "-i", str(raw_video),
                "-t", str(duration),
                "-filter_complex", filter_complex,
                "-c:v", "h264_nvenc", "-preset", "p5", "-cq", "20", "-b:v", "8M", "-maxrate", "12M",
                "-c:a", "aac", "-b:a", "192k",
                "-pix_fmt", "yuv420p",
                str(output_path), "-y"
            ]
            try:
                res = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
                if res.returncode == 0:
                    return True
            except subprocess.TimeoutExpired:
                print("NVENC render timed out. Falling back to CPU...")
            print("NVENC unavailable or encountered an error. Falling back to CPU...")

        # CPU Fallback
        cmd_cpu = [
            "ffmpeg", "-i", str(raw_video),
            "-t", str(duration),
            "-filter_complex", filter_complex,
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "19",
            "-c:a", "aac", "-b:a", "192k",
            "-pix_fmt", "yuv420p",
            str(output_path), "-y"
        ]
        try:
            res_cpu = subprocess.run(cmd_cpu, capture_output=True, text=True, timeout=600)
            return res_cpu.returncode == 0
        except subprocess.TimeoutExpired:
            print("CPU render timed out.")
            return False
