#!/usr/bin/env python3
"""
エピソードJSON 1枚から：
1. VOICEVOX ローカル音声(0円)＋効果音＋環境BGMの合成＆タイムライン生成
2. Playwright + WebGL 3Dミニチュア紙面レンダラーによる 1080x1920 60fps マスターMP4生成 (out/<slug>.mp4)
3. Cloudflare Pages 無料枠(25MB制限)対応の Web配信用60fps MP4生成 (site/videos/<slug>.mp4)
4. サイト棚用サムネイルPNG生成 (site/thumbs/<slug>.png)
を一気通貫で実行する汎用エピソードビルダー。
"""
import base64
import json
import math
import os
import subprocess
import sys
import time
import wave
import struct
from playwright.sync_api import sync_playwright

sys.path.insert(0, os.path.dirname(__file__))
from generate_audio import pick_speaker, synth_voicevox, read_wav_mono, make_sfx
from render_short import find_ffmpeg, decode_data_url

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
ENGINE_DIR = os.path.join(BASE_DIR, "engine")
OUT_DIR = os.path.join(BASE_DIR, "out")
SITE_VID_DIR = os.path.join(BASE_DIR, "portal-template", "videos")
SITE_THUMB_DIR = os.path.join(BASE_DIR, "portal-template", "thumbs")


def build_audio_for_spec(spec):
    slug = spec["slug"]
    vox_dir = os.path.join(ENGINE_DIR, "vox_cache", slug)
    os.makedirs(vox_dir, exist_ok=True)
    speaker_id = pick_speaker()
    sr = 44100
    cursor = 0.25
    timeline_scenes = []
    voice_events = []
    sfx_events = []

    for idx, sc in enumerate(spec["scenes"]):
        wav_path = os.path.join(vox_dir, f"{idx:02d}_{sc['id']}.wav")
        synth_voicevox(sc["speech"], speaker_id, wav_path)
        w_sr, samples = read_wav_mono(wav_path)
        assert w_sr == sr
        voice_dur = len(samples) / sr
        start_t = cursor
        end_t = start_t + voice_dur + sc.get("pause_after", 0.30)

        timeline_scenes.append({
            "index": idx,
            "id": sc["id"],
            "start": round(start_t if idx > 0 else 0.0, 4),
            "voice_start": round(start_t, 4),
            "voice_end": round(start_t + voice_dur, 4),
            "end": round(end_t, 4),
            "telop": sc["telop"],
            "qtag": sc.get("qtag", ""),
            "credit": sc.get("credit", ""),
            "speech": sc["speech"],
        })
        voice_events.append((int(start_t * sr), samples))
        for kind, offset in sc.get("sfx", []):
            sfx_events.append((int((start_t + offset) * sr), make_sfx(kind, sr)))
        cursor = end_t

    total_dur = round(cursor + 0.25, 3)
    total_samples = int(total_dur * sr)
    mix = [0.0] * total_samples

    chords = [
        [261.63, 329.63, 392.00, 493.88],
        [220.00, 261.63, 329.63, 392.00],
        [174.61, 220.00, 261.63, 349.23],
        [196.00, 246.94, 293.66, 392.00],
    ]
    beat_len = 2.4
    for b in range(int(total_dur / beat_len) + 2):
        chord = chords[b % len(chords)]
        for step, freq in enumerate(chord):
            start_idx = int((b * beat_len + step * 0.42) * sr)
            for i in range(int(2.1 * sr)):
                pos = start_idx + i
                if pos >= total_samples:
                    break
                sec = i / sr
                env = (1.0 - math.exp(-sec * 35.0)) * math.exp(-sec * 1.45)
                fade_end = max(0.0, min(1.0, (total_dur - pos / sr) / 1.2))
                val = 0.74 * math.sin(2 * math.pi * freq * sec) + 0.20 * math.sin(4 * math.pi * freq * sec) * math.exp(-sec * 3.0)
                mix[pos] += val * env * 0.032 * fade_end

    for start_idx, sfx in sfx_events:
        for i, v in enumerate(sfx):
            pos = start_idx + i
            if 0 <= pos < total_samples:
                mix[pos] += v

    for start_idx, samples in voice_events:
        for i, v in enumerate(samples):
            pos = start_idx + i
            if 0 <= pos < total_samples:
                mix[pos] += v * 0.92

    pcm = bytearray()
    for v in mix:
        if v > 0.96:
            v = 0.96 + 0.03 * math.tanh((v - 0.96) * 10)
        elif v < -0.96:
            v = -0.96 + 0.03 * math.tanh((v + 0.96) * 10)
        pcm += struct.pack("<h", max(-32767, min(32767, int(v * 32767))))

    wav_out = os.path.join(vox_dir, "audio_master.wav")
    with wave.open(wav_out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(bytes(pcm))

    tl = {
        "fps": 60,
        "width": 1080,
        "height": 1920,
        "duration": total_dur,
        "total_frames": int(round(total_dur * 60)),
        "speaker_id": speaker_id,
        "scenes": timeline_scenes,
    }
    with open(os.path.join(vox_dir, "timeline.json"), "w", encoding="utf-8") as f:
        json.dump(tl, f, ensure_ascii=False, indent=2)
    return wav_out, tl


def render_episode(json_path):
    with open(json_path, "r", encoding="utf-8") as f:
        spec = json.load(f)
    slug = spec["slug"]
    print(f"\n=== Building [{slug}] for channel: {spec['channel']} ===", flush=True)
    wav_path, tl = build_audio_for_spec(spec)
    fps = tl["fps"]
    total_frames = tl["total_frames"]
    print(f"Audio ready: {tl['duration']:.2f}s ({total_frames} frames @ {fps}fps)", flush=True)

    os.makedirs(OUT_DIR, exist_ok=True)
    os.makedirs(SITE_VID_DIR, exist_ok=True)
    os.makedirs(SITE_THUMB_DIR, exist_ok=True)

    master_mp4 = os.path.join(OUT_DIR, f"{slug}.mp4")
    web_mp4 = os.path.join(SITE_VID_DIR, f"{slug}.mp4")
    thumb_png = os.path.join(SITE_THUMB_DIR, f"{slug}.png")
    ffmpeg_bin = find_ffmpeg()

    cmd = [
        ffmpeg_bin, "-y",
        "-f", "image2pipe", "-vcodec", "mjpeg", "-framerate", str(fps), "-i", "-",
        "-i", wav_path,
        "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p", "-r", str(fps),
        "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart",
        master_mp4,
    ]

    stage_url = "file://" + os.path.join(ENGINE_DIR, "stage3d_multi.html")
    t0 = time.time()

    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=True,
            args=["--use-gl=angle", "--enable-webgl", "--ignore-gpu-blocklist"],
        )
        page = browser.new_page(viewport={"width": 1080, "height": 1920, "device_scale_factor": 1})
        page.goto(stage_url, wait_until="load")
        page.evaluate("([spec, tl]) => { window.initEpisode(spec); window.__TL = tl; }", [spec, tl])

        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
        assert proc.stdin is not None

        batch_size = 12
        for start_f in range(0, total_frames, batch_size):
            end_f = min(total_frames, start_f + batch_size)
            times = [f / fps for f in range(start_f, end_f)]
            urls = page.evaluate("(ts) => ts.map(t => window.renderFrameAt(t, window.__TL))", times)
            for u in urls:
                proc.stdin.write(decode_data_url(u))
            if start_f % 480 == 0 or end_f == total_frames:
                print(f"  [{slug}] {end_f}/{total_frames} frames ({end_f/total_frames*100:.0f}%) in {time.time()-t0:.1f}s", flush=True)

        proc.stdin.close()
        err = proc.stderr.read().decode("utf-8", errors="replace") if proc.stderr else ""
        ret = proc.wait()
        if ret != 0:
            raise RuntimeError(f"ffmpeg failed for {slug}: {err}")

        # サムネイル画像出力 (Scene 1 の見どころフレーム)
        thumb_t = tl["scenes"][1]["start"] + 1.65
        page.evaluate("(t) => window.renderFrameAt(t, window.__TL)", thumb_t)
        page.locator("#out-canvas").screenshot(path=thumb_png, type="png")
        browser.close()

    # Cloudflare Pages 無料枠(25MB以下)対応のWebプレビュー版を生成
    subprocess.run([
        ffmpeg_bin, "-y", "-i", master_mp4,
        "-c:v", "libx264", "-preset", "medium", "-crf", "24", "-pix_fmt", "yuv420p", "-r", str(fps),
        "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart",
        web_mp4
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    m_mb = os.path.getsize(master_mp4) / (1024 * 1024)
    w_mb = os.path.getsize(web_mp4) / (1024 * 1024)
    print(f"DONE [{slug}]: Master={m_mb:.1f}MB | Web(<=25MB)={w_mb:.1f}MB | Thumb={thumb_png}", flush=True)


if __name__ == "__main__":
    for p in sys.argv[1:]:
        render_episode(p)
