#!/usr/bin/env python3
"""
yt-dlp を使って競合・参考ショート動画チャンネル（例: @chinotokuiten 等）の
直近ショート一覧と再生数を収集し、再生数上位の「伸びている『なぜ？』切り口ランキング」を出力するツール。
※台本や表現のコピーは行わず、「どんな疑問・尺が視聴者に求められているか」の企画リサーチのみに使う。
"""
import argparse
import json
import subprocess
from pathlib import Path


def harvest_channel_shorts(channel_url: str, limit: int = 15) -> list[dict]:
    url = channel_url.rstrip("/")
    if not url.endswith("/shorts"):
        url += "/shorts"
    # まずショートID一覧を高速取得し、各動画の正確な再生数・高評価数・尺を取得する
    flat_cmd = ["yt-dlp", "--no-update", "--flat-playlist", "--dump-json", "--playlist-end", str(limit), url]
    proc = subprocess.run(flat_cmd, capture_output=True, text=True, check=False)
    ids = []
    for line in proc.stdout.splitlines():
        if not line.strip():
            continue
        try:
            d = json.loads(line)
            if d.get("id"):
                ids.append(d["id"])
        except Exception:
            continue

    if not ids:
        return []

    detail_cmd = [
        "yt-dlp", "--no-update", "--skip-download", "--dump-json", "--no-warnings",
        *[f"https://www.youtube.com/shorts/{vid}" for vid in ids]
    ]
    dproc = subprocess.run(detail_cmd, capture_output=True, text=True, check=False)
    rows = []
    for line in dproc.stdout.splitlines():
        if not line.strip():
            continue
        try:
            d = json.loads(line)
        except Exception:
            continue
        rows.append({
            "id": d.get("id"),
            "title": d.get("title"),
            "view_count": d.get("view_count") or 0,
            "like_count": d.get("like_count") or 0,
            "duration": d.get("duration"),
            "upload_date": d.get("upload_date"),
            "url": f"https://www.youtube.com/shorts/{d.get('id')}",
        })
    rows.sort(key=lambda r: r["view_count"], reverse=True)
    return rows


def main():
    ap = argparse.ArgumentParser(description="競合ショート動画の再生数上位テーマをリサーチする")
    ap.add_argument("channels", nargs="+", help="調査するチャンネルURL (例: https://www.youtube.com/@chinotokuiten)")
    ap.add_argument("--limit", type=int, default=25)
    ap.add_argument("--out", type=Path, default=Path("rival_shorts_ranking.json"))
    args = ap.parse_args()

    report = {}
    for ch in args.channels:
        items = harvest_channel_shorts(ch, args.limit)
        report[ch] = items
        print(f"\n=== {ch} (Top {min(10, len(items))}/{len(items)}) ===")
        for i, it in enumerate(items[:10], 1):
            print(f"  {i:2d}. [{it['view_count']:,} views] {it['title']} ({it['url']})")

    args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"\nSaved ranking to {args.out}")


if __name__ == "__main__":
    main()
