#!/usr/bin/python3
"""Inspect Erhai video support or exercise a specific decoder with a local clip."""
import argparse
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

CODECS = {"h264": "h264", "hevc": "h265", "vp9": "vp9", "av1": "av1"}
FIRMWARE = Path("/usr/lib/firmware/qcom/sm8750/erhai/vpu35_4v.mbn")


def capture(command):
    return subprocess.run(command, stdout=subprocess.PIPE, text=True,
                          check=True, timeout=60).stdout


def status():
    print("Local Iris firmware:", "present" if any(
        Path(str(FIRMWARE) + suffix).is_file() for suffix in ("", ".xz", ".zst")
    ) else "not found")
    for node in sorted(Path("/sys/class/video4linux").glob("video*/name")):
        print("/dev/" + node.parent.name, node.read_text().strip())
    for program in ("ffmpeg", "ffprobe", "mpv", "gst-launch-1.0", "erhai-gst-va", "vainfo",
                    "firefox", "chromium"):
        print(program, shutil.which(program) or "missing")
    if shutil.which("ffmpeg"):
        decoders = capture(["ffmpeg", "-hide_banner", "-decoders"])
        print("FFmpeg decoder builds:", *sorted(set(re.findall(r'\b\w+_v4l2m2m\b', decoders))))
    if shutil.which("gst-inspect-1.0"):
        for codec in CODECS.values():
            name = f"v4l2{codec}dec"
            result = subprocess.run(["gst-inspect-1.0", name], timeout=20,
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            print(name, "registered" if result.returncode == 0 else "unavailable")


def hashes(output):
    frames = []
    for line in output.splitlines():
        if not line or line.startswith("#"):
            continue
        digest = line.split(",")[-1].strip()
        if not re.fullmatch("[0-9a-f]{32}", digest):
            raise ValueError("Invalid framemd5 output")
        frames.append(digest)
    if not frames:
        raise ValueError("No decoded frames")
    return frames


def verify(path, codec, pixel_format):
    def decode(decoder):
        return hashes(capture(["ffmpeg", "-nostdin", "-v", "error", "-xerror",
                               "-c:v", decoder, "-i", path, "-map", "0:v:0",
                               "-frames:v", "60", "-fps_mode", "passthrough",
                               "-pix_fmt", pixel_format, "-f", "framemd5", "-"]))

    software = decode("libdav1d" if codec == "av1" else codec)
    hardware = decode(codec + "_v4l2m2m")
    if hardware != software:
        raise ValueError("Hardware and software frame hashes differ")
    print(f"{codec}_v4l2m2m matched {len(hardware)} software frames ({pixel_format})")


def encode(codec, device):
    """Round-trip a generated 60-frame pattern through a named VA encoder."""
    env = dict(os.environ, LIBVA_DRIVER_NAME="v4l2")
    with tempfile.TemporaryDirectory() as tmp:
        output = Path(tmp) / "video.mkv"
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-xerror",
                        "-vaapi_device", device, "-f", "lavfi", "-i",
                        "testsrc2=size=1280x720:rate=30", "-frames:v", "60",
                        "-vf", "format=nv12,hwupload", "-c:v", codec + "_vaapi",
                        "-bf", "0", "-b:v", "4M", output],
                       check=True, env=env, timeout=60)
        frames = hashes(capture(["ffmpeg", "-nostdin", "-v", "error", "-xerror",
                                 "-c:v", codec, "-i", output, "-fps_mode", "passthrough",
                                 "-f", "framemd5", "-"]))
        if len(frames) != 60:
            raise ValueError(f"Expected 60 frames, got {len(frames)}")
        print(f"{codec}_vaapi produced 60 software-decodable frames")


def gst(path, codec, va=False):
    if va and codec == "av1":
        raise ValueError("Use the Denial V4L2 path for AV1")
    demux = {".webm": "matroskademux", ".mkv": "matroskademux", ".mp4": "qtdemux"}
    if path.suffix.lower() not in demux:
        raise ValueError("Use a local MP4, MKV or WebM clip")
    name = CODECS[codec]
    prefix = ["erhai-gst-va"] if va else []
    decoder = ("va" if va else "v4l2") + name + "dec"
    # Feed a file descriptor so filenames never enter the pipeline grammar.
    with path.open("rb") as clip:
        pipeline = prefix + [
            "gst-launch-1.0", "-v", "filesrc", "location=/proc/self/fd/0", "!",
            demux[path.suffix.lower()], "name=d", "d.video_0", "!",
            "queue", "!", name + "parse", "!", decoder,
            "!", "fakesink", "sync=false", "silent=false", "num-buffers=60",
        ]
        result = subprocess.run(pipeline, stdin=clip, check=True, timeout=60,
                                stdout=subprocess.PIPE, text=True,
                                env=dict(os.environ, LC_ALL="C", GST_DEBUG_NO_COLOR="1"))
    print(result.stdout, end="")
    if not re.search(r"last-message\s*=\s*chain\s+", result.stdout):
        raise ValueError(f"{decoder} produced no confirmed sink buffers")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("status", "verify", "mpv", "gst", "gst-va",
                                          "encode-h264", "encode-hevc"))
    parser.add_argument("--device", type=Path, help="DRM render node for VA encode")
    parser.add_argument("clip", nargs="?", type=Path)
    args = parser.parse_args()
    if args.action.startswith("encode-"):
        if not args.device or args.clip or not args.device.is_char_device():
            parser.error("Pass --device with the MSM DRM render node and no clip")
        return encode(args.action.split("-")[1], args.device)
    if args.action == "status":
        return status()
    if not args.clip or not args.clip.is_file():
        parser.error("Supply a local video file")
    path = args.clip.resolve()
    stream = capture(["ffprobe", "-v", "error", "-select_streams", "v:0",
                      "-show_entries", "stream=codec_name,pix_fmt", "-of", "default=nw=1", path])
    fields = dict(line.split("=", 1) for line in stream.splitlines() if "=" in line)
    codec = fields.get("codec_name")
    if codec not in CODECS:
        parser.error("Expected H.264, HEVC, VP9 or AV1")
    if args.action == "verify":
        formats = {"yuv420p": "nv12", "nv12": "nv12", "yuv420p10le": "p010le", "p010le": "p010le"}
        if fields.get("pix_fmt") not in formats:
            parser.error("Use an 8-bit or 10-bit 4:2:0 clip")
        verify(path, codec, formats[fields["pix_fmt"]])
    elif args.action == "mpv":
        subprocess.run(["mpv", "--no-config", "--vd=" + codec + "_v4l2m2m",
                        "--msg-level=vd=debug", "--", path], check=True)
    else:
        gst(path, codec, va=args.action == "gst-va")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        sys.exit(f"erhai-video: {exc}")
