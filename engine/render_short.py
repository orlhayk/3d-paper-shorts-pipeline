#!/usr/bin/env python3
"""
Playwright (Headless Chromium + WebGL GPU) で engine/stage3d.html を駆動し、
1080x1920・60fps の連番フレームを ffmpeg に直接パイプして高品質 H.264 MP4 を書き出す。
--preview 指定時は各シーンの検品用スチル画像を出力する。
"""
import argparse
import base64
import json
import os
import subprocess
import sys
import time
from playwright.sync_api import sync_playwright

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
ENGINE_DIR = os.path.join(BASE_DIR, "engine")
OUT_DIR = os.path.join(BASE_DIR, "out")
SITE_THUMB_DIR = os.path.join(BASE_DIR, "portal-template", "thumbs")
FFMPEG_CANDIDATES = [
    "/opt/homebrew/bin/ffmpeg",
    "/usr/local/bin/ffmpeg",
    "ffmpeg",
]


def find_ffmpeg():
    for c in FFMPEG_CANDIDATES:
        if os.path.isfile(c) and os.access(c, os.X_OK):
            return c
    return "ffmpeg"


def decode_data_url(data_url: str) -> bytes:
    _, b64 = data_url.split(",", 1)
    return base64.b64decode(b64)


def run_preview():
    tl_path = os.path.join(ENGINE_DIR, "timeline.json")
    with open(tl_path, "r", encoding="utf-8") as f:
        tl = json.load(f)

    prev_dir = os.path.join(OUT_DIR, "preview_frames")
    os.makedirs(prev_dir, exist_ok=True)
    os.makedirs(SITE_THUMB_DIR, exist_ok=True)

    stage_url = "file://" + os.path.join(ENGINE_DIR, "stage3d.html")

    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=True,
            args=["--use-gl=angle", "--enable-webgl", "--ignore-gpu-blocklist"],
        )
        page = browser.new_page(viewport={"width": 1080, "height": 1920, "device_scale_factor": 1})
        page.goto(stage_url, wait_until="load")

        # 各シーンの中盤とトランジション瞬間を撮影
        shots = []
        for sc in tl["scenes"]:
            mid_t = sc["start"] + (sc["end"] - sc["start"]) * 0.62
            shots.append((f"scene_{sc['index']:02d}_{sc['id']}.jpg", mid_t))
        # モーションブラー確認用（Scene 3 -> Scene 4 の高速パン中）
        s4_start = tl["scenes"][4]["start"]
        shots.append(("motion_blur_pan.jpg", s4_start + 0.32))

        for fname, t in shots:
            data_url = page.evaluate("([t, tl]) => window.renderFrameAt(t, tl)", [t, tl])
            out_p = os.path.join(prev_dir, fname)
            with open(out_p, "wb") as wf:
                wf.write(decode_data_url(data_url))
            print(f"Saved preview {out_p} (t={t:.2f}s)")

        # サイト用サムネイルも Scene 1 後半から高画質保存
        thumb_t = tl["scenes"][1]["start"] + 1.8
        page.evaluate("([t, tl]) => window.renderFrameAt(t, tl)", [thumb_t, tl])
        page.locator("#out-canvas").screenshot(
            path=os.path.join(SITE_THUMB_DIR, "demo-980yen.png"),
            type="png",
        )
        browser.close()


def run_full_render():
    tl_path = os.path.join(ENGINE_DIR, "timeline.json")
    wav_path = os.path.join(ENGINE_DIR, "audio_master.wav")
    out_mp4 = os.path.join(OUT_DIR, "naze_demo_short.mp4")

    with open(tl_path, "r", encoding="utf-8") as f:
        tl = json.load(f)

    fps = tl["fps"]
    total_frames = tl["total_frames"]
    ffmpeg_bin = find_ffmpeg()

    os.makedirs(OUT_DIR, exist_ok=True)
    os.makedirs(SITE_THUMB_DIR, exist_ok=True)

    cmd = [
        ffmpeg_bin,
        "-y",
        "-f", "image2pipe",
        "-vcodec", "mjpeg",
        "-framerate", str(fps),
        "-i", "-",
        "-i", wav_path,
        "-c:v", "libx264",
        "-preset", "medium",
        "-crf", "18",
        "-pix_fmt", "yuv420p",
        "-r", str(fps),
        "-c:a", "aac",
        "-b:a", "192k",
        "-shortest",
        "-movflags", "+faststart",
        out_mp4,
    ]

    stage_url = "file://" + os.path.join(ENGINE_DIR, "stage3d.html")
    t0 = time.time()

    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=True,
            args=["--use-gl=angle", "--enable-webgl", "--ignore-gpu-blocklist"],
        )
        page = browser.new_page(viewport={"width": 1080, "height": 1920, "device_scale_factor": 1})
        page.goto(stage_url, wait_until="load")
        # タイムラインをブラウザ側に一度だけ渡して高速化
        page.evaluate("(tl) => { window.__TIMELINE = tl; }", tl)

        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
        assert proc.stdin is not None

        # バッチ単位（15フレームずつ）でブラウザからJPEG Base64配列を受け取りI/Oオーバーヘッドを削減
        batch_size = 12
        for start_f in range(0, total_frames, batch_size):
            end_f = min(total_frames, start_f + batch_size)
            times = [f / fps for f in range(start_f, end_f)]
            urls = page.evaluate(
                "(ts) => ts.map(t => window.renderFrameAt(t, window.__TIMELINE))",
                times,
            )
            for u in urls:
                proc.stdin.write(decode_data_url(u))
            if start_f % 240 == 0 or end_f == total_frames:
                elapsed = time.time() - t0
                pct = (end_f / total_frames) * 100
                print(f"Rendered {end_f}/{total_frames} frames ({pct:.1f}%) in {elapsed:.1f}s", flush=True)

        proc.stdin.close()
        stderr_out = proc.stderr.read().decode("utf-8", errors="replace") if proc.stderr else ""
        ret = proc.wait()

        # サムネイル更新
        thumb_t = tl["scenes"][1]["start"] + 1.8
        page.evaluate("(t) => window.renderFrameAt(t, window.__TIMELINE)", thumb_t)
        page.locator("#out-canvas").screenshot(
            path=os.path.join(SITE_THUMB_DIR, "demo-980yen.png"),
            type="png",
        )
        browser.close()

    if ret != 0:
        print(stderr_out, file=sys.stderr)
        sys.exit(ret)

    size_mb = os.path.getsize(out_mp4) / (1024 * 1024)
    print(f"SUCCESS: {out_mp4} ({size_mb:.2f} MB, {total_frames} frames @ {fps}fps)")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--preview", action="store_true")
    args = ap.parse_args()
    if args.preview:
        run_preview()
    else:
        run_full_render()
