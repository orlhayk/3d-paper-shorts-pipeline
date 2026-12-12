#!/usr/bin/env python3
"""
VOICEVOX ローカルエンジン(0円)で全6シーンのナレーションを生成し、
各シーンの正確な開始・終了時刻(timeline.json)と、
効果音(紙めくり・硬貨・鉛筆・カメラ移動)・環境BGMをミックスしたマスター音声を作成する。
"""
import json
import math
import os
import random
import struct
import urllib.parse
import urllib.request
import wave

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
OUT_DIR = os.path.join(BASE_DIR, "out")
ENGINE_DIR = os.path.join(BASE_DIR, "engine")
VOICEVOX_URL = "http://127.0.0.1:50021"

# No.7 アナウンス(30) = 知的で聞き取りやすいドキュメンタリー調（予備: 青山龍星 13 / 冥鳴ひまり 14 / 四国めたん 2）
PREFERRED_SPEAKERS = [30, 13, 14, 2]

SCENES = [
    {
        "id": "s0_intro",
        "speech": "お店で値札を見ると、千円ではなく、九百八十円ばかり並んでいます。",
        "telop": "なぜ「980円」ばかりなのか？",
        "qtag": "",
        "credit": "",
        "pause_after": 0.35,
        "sfx": [("whoosh", 0.15)]
    },
    {
        "id": "s1_coins",
        "speech": "実際の差は、十円玉たった二枚。二パーセントしか違わないのに、なぜこんなに安く見えるのでしょう。",
        "telop": "実際の差は、10円玉たった2枚（2%）。",
        "qtag": "Q. なぜ980円ばかり？",
        "credit": "",
        "pause_after": 0.40,
        "sfx": [("coin", 0.55), ("coin", 0.92)]
    },
    {
        "id": "s2_book",
        "speech": "実は人の脳には、数字を左端から読んで、途中で判断を終えてしまう癖があります。",
        "telop": "脳は「左端の数字」で値段を判断する。",
        "qtag": "Q. なぜ980円ばかり？",
        "credit": "",
        "pause_after": 0.35,
        "sfx": [("whoosh", 0.05), ("page_turn", 0.65)]
    },
    {
        "id": "s3_pencil",
        "speech": "千円の左端は一で四桁。九百八十円は九で三桁。脳は二十円の差ではなく、桁がひとつ下がったと錯覚するのです。",
        "telop": "「20円安い」ではなく「1桁下がった」と錯覚する。",
        "qtag": "Q. なぜ980円ばかり？",
        "credit": "",
        "pause_after": 0.38,
        "sfx": [("tap", 0.45), ("pen", 1.85)]
    },
    {
        "id": "s4_study",
        "speech": "二千五年の消費者実験でも、同じ一セントの値引きなのに、左の数字が変わる時だけ、安いと感じる人が跳ね上がりました。",
        "telop": "左の数字が変わる時だけ、お得感が跳ね上がる。",
        "qtag": "Q. なぜ980円ばかり？",
        "credit": "研究: Thomas & Morwitz (2005) Journal of Consumer Research",
        "pause_after": 0.40,
        "sfx": [("whoosh", 0.05), ("tap", 1.20)]
    },
    {
        "id": "s5_outro",
        "speech": "九百八十円という値札は、二十円のおまけではなく、脳の物差しをずらす仕組みだったのです。あなたの周りのなぜも、標本室で待っています。",
        "telop": "980円は、脳の物差しをずらす発明だった。",
        "qtag": "なぜの標本室｜全ジャンル募集",
        "credit": "出典とテーマ投函は「なぜの標本室」公式サイトへ",
        "pause_after": 0.85,
        "sfx": [("whoosh", 0.08)]
    }
]


def pick_speaker():
    req = urllib.request.urlopen(f"{VOICEVOX_URL}/speakers", timeout=5)
    speakers = json.loads(req.read().decode("utf-8"))
    avail = set()
    for sp in speakers:
        for st in sp.get("styles", []):
            avail.add(st["id"])
    for pref in PREFERRED_SPEAKERS:
        if pref in avail:
            return pref
    return next(iter(avail))


def synth_voicevox(text, speaker_id, out_wav):
    q_url = f"{VOICEVOX_URL}/audio_query?text={urllib.parse.quote(text)}&speaker={speaker_id}"
    req = urllib.request.Request(q_url, method="POST")
    with urllib.request.urlopen(req, timeout=15) as resp:
        query = json.loads(resp.read().decode("utf-8"))

    query["speedScale"] = 1.24
    query["pitchScale"] = -0.01
    query["intonationScale"] = 1.12
    query["prePhonemeLength"] = 0.05
    query["postPhonemeLength"] = 0.08
    query["outputSamplingRate"] = 44100
    query["outputStereo"] = False

    s_url = f"{VOICEVOX_URL}/synthesis?speaker={speaker_id}"
    s_req = urllib.request.Request(
        s_url,
        data=json.dumps(query).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(s_req, timeout=30) as resp:
        wav_bytes = resp.read()
    with open(out_wav, "wb") as f:
        f.write(wav_bytes)


def read_wav_mono(path):
    with wave.open(path, "rb") as w:
        sr = w.getframerate()
        n = w.getnframes()
        ch = w.getnchannels()
        raw = w.readframes(n)
        samples = struct.unpack(f"<{n * ch}h", raw)
        if ch > 1:
            samples = samples[::ch]
        return sr, [s / 32768.0 for s in samples]


def make_sfx(kind, sr=44100):
    rng = random.Random(42 + len(kind))
    out = []
    if kind == "whoosh":
        dur = 0.34
        n = int(sr * dur)
        lp = 0.0
        for i in range(n):
            t = i / n
            env = math.sin(math.pi * t) ** 1.6 * 0.16
            white = rng.uniform(-1.0, 1.0)
            alpha = 0.05 + 0.14 * math.sin(math.pi * t)
            lp = lp + alpha * (white - lp)
            out.append(lp * env)
    elif kind == "page_turn":
        dur = 0.48
        n = int(sr * dur)
        bp = 0.0
        for i in range(n):
            t = i / n
            env = (t ** 0.5) * ((1.0 - t) ** 1.3) * 0.38
            white = rng.uniform(-1.0, 1.0)
            bp = 0.72 * bp + 0.28 * white
            flutter = 0.7 + 0.3 * math.sin(2 * math.pi * 16 * t)
            out.append((white - bp * 0.6) * env * flutter)
    elif kind == "coin":
        dur = 0.42
        n = int(sr * dur)
        for i in range(n):
            sec = i / sr
            env = math.exp(-sec * 16.0) * 0.22
            tone = (
                0.55 * math.sin(2 * math.pi * 2480 * sec)
                + 0.30 * math.sin(2 * math.pi * 3920 * sec)
                + 0.15 * math.sin(2 * math.pi * 5840 * sec)
            )
            click = math.exp(-sec * 120.0) * rng.uniform(-0.4, 0.4)
            out.append((tone + click) * env)
    elif kind == "tap":
        dur = 0.14
        n = int(sr * dur)
        for i in range(n):
            sec = i / sr
            env = math.exp(-sec * 42.0) * 0.25
            tone = math.sin(2 * math.pi * 320 * sec) * 0.7 + rng.uniform(-0.3, 0.3)
            out.append(tone * env)
    elif kind == "pen":
        dur = 0.45
        n = int(sr * dur)
        for i in range(n):
            t = i / n
            env = math.sin(math.pi * t) * 0.11
            scratch = rng.uniform(-1.0, 1.0) * (0.5 + 0.5 * math.sin(2 * math.pi * 38 * t))
            out.append(scratch * env)
    return out


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    vox_dir = os.path.join(ENGINE_DIR, "vox_cache")
    os.makedirs(vox_dir, exist_ok=True)

    speaker_id = pick_speaker()
    print(f"Using VOICEVOX speaker_id={speaker_id}")

    sr = 44100
    lead_in = 0.25
    cursor = lead_in
    timeline_scenes = []
    voice_events = []
    sfx_events = []

    for idx, sc in enumerate(SCENES):
        wav_path = os.path.join(vox_dir, f"{idx:02d}_{sc['id']}.wav")
        synth_voicevox(sc["speech"], speaker_id, wav_path)
        w_sr, samples = read_wav_mono(wav_path)
        assert w_sr == sr, f"Unexpected sample rate {w_sr}"
        voice_dur = len(samples) / sr
        start_t = cursor
        end_t = start_t + voice_dur + sc["pause_after"]

        timeline_scenes.append({
            "index": idx,
            "id": sc["id"],
            "start": round(start_t if idx > 0 else 0.0, 4),
            "voice_start": round(start_t, 4),
            "voice_end": round(start_t + voice_dur, 4),
            "end": round(end_t, 4),
            "telop": sc["telop"],
            "qtag": sc["qtag"],
            "credit": sc["credit"],
            "speech": sc["speech"],
        })
        voice_events.append((int(start_t * sr), samples))
        for kind, offset in sc.get("sfx", []):
            sfx_events.append((int((start_t + offset) * sr), make_sfx(kind, sr)))

        cursor = end_t

    total_dur = round(cursor + 0.25, 3)
    total_samples = int(total_dur * sr)
    mix = [0.0] * total_samples

    # 1. 穏やかで知的なアコースティック環境BGM（控えめなアルペジオ和音）
    chords = [
        [261.63, 329.63, 392.00, 493.88],  # Cmaj7
        [220.00, 261.63, 329.63, 392.00],  # Am7
        [174.61, 220.00, 261.63, 349.23],  # Fmaj7
        [196.00, 246.94, 293.66, 392.00],  # G6
    ]
    beat_len = 2.4
    n_beats = int(total_dur / beat_len) + 2
    for b in range(n_beats):
        chord = chords[b % len(chords)]
        for step, freq in enumerate(chord):
            note_start = b * beat_len + step * 0.42
            start_idx = int(note_start * sr)
            note_n = int(2.1 * sr)
            for i in range(note_n):
                pos = start_idx + i
                if pos >= total_samples:
                    break
                sec = i / sr
                env = (1.0 - math.exp(-sec * 35.0)) * math.exp(-sec * 1.45)
                fade_end = min(1.0, (total_dur - pos / sr) / 1.2)
                if fade_end < 0:
                    fade_end = 0.0
                val = (
                    0.72 * math.sin(2 * math.pi * freq * sec)
                    + 0.22 * math.sin(2 * math.pi * freq * 2.0 * sec) * math.exp(-sec * 3.0)
                    + 0.06 * math.sin(2 * math.pi * freq * 3.0 * sec) * math.exp(-sec * 5.0)
                )
                mix[pos] += val * env * 0.032 * fade_end

    # 2. 効果音ミックス
    for start_idx, sfx in sfx_events:
        for i, v in enumerate(sfx):
            pos = start_idx + i
            if 0 <= pos < total_samples:
                mix[pos] += v

    # 3. ナレーション音声ミックス（クリアに前面へ）
    for start_idx, samples in voice_events:
        for i, v in enumerate(samples):
            pos = start_idx + i
            if 0 <= pos < total_samples:
                mix[pos] += v * 0.92

    # ソフトリミッター & WAV書き出し
    pcm = bytearray()
    for v in mix:
        if v > 0.96:
            v = 0.96 + 0.03 * math.tanh((v - 0.96) * 10)
        elif v < -0.96:
            v = -0.96 + 0.03 * math.tanh((v + 0.96) * 10)
        pcm += struct.pack("<h", max(-32767, min(32767, int(v * 32767))))

    master_wav = os.path.join(ENGINE_DIR, "audio_master.wav")
    with wave.open(master_wav, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(bytes(pcm))

    timeline = {
        "fps": 60,
        "width": 1080,
        "height": 1920,
        "duration": total_dur,
        "total_frames": int(round(total_dur * 60)),
        "speaker_id": speaker_id,
        "scenes": timeline_scenes,
    }
    tl_path = os.path.join(ENGINE_DIR, "timeline.json")
    with open(tl_path, "w", encoding="utf-8") as f:
        json.dump(timeline, f, ensure_ascii=False, indent=2)

    print(f"Generated {master_wav} ({total_dur:.2f}s, {timeline['total_frames']} frames @ 60fps)")
    for s in timeline_scenes:
        print(f"  Scene {s['index']} [{s['id']}]: {s['start']:.2f}s -> {s['end']:.2f}s | {s['telop']}")


if __name__ == "__main__":
    main()
