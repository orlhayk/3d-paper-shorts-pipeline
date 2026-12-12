#!/usr/bin/env python3
"""
新作ショート企画JSON 1枚（または複数枚）から：
1. 60fps 3D紙面動画＆Web版＆サムネ生成 (build_episode.py)
2. 担当YouTubeチャンネルへの予約公開＆API読み戻し検証
3. 監視台帳 (state/videos_catalog.json) への自動登録
4. 公開サイト (https://your-portal.example.com/) の標本棚への自動追加・検品・自動公開 (sync-site)
5. PDCA作戦盤HTMLの更新 (pdca)
までを1コマンドで完結させる出荷パイプライン。
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, os.path.dirname(__file__))
from build_episode import render_episode
from naze_pdca_runner import (
    API,
    BASE_DIR,
    CATALOG_FILE,
    CHANNEL_CONFIGS,
    JST,
    bootstrap_catalog_if_needed,
    cmd_pdca,
    cmd_sync_site,
    get_access_token,
    yt_get,
)

PORTAL_URL = "https://your-portal.example.com/"

CHANNEL_NAME_TO_GENRE = {
    "数字でわかる老後とお金": "money",
    "世界の分かれ道": "history",
    "AIのなぜ研究所【ゆっくり解説】": "tech",
    "AIのなぜ研究所": "tech",
    "ねこいぬ日和": "animal",
}


def find_next_free_slot_utc(tok: str, uploads_pl: str, hour_jst: str) -> str:
    """そのチャンネルでまだ予約が入っていない一番近い未来日の指定時刻(JST)を自動算出する。"""
    pl = yt_get(f"{API}/playlistItems?part=contentDetails&playlistId={uploads_pl}&maxResults=25", tok)
    vids = [it["contentDetails"]["videoId"] for it in pl.get("items", [])]
    taken_dates = set()
    if vids:
        vres = yt_get(f"{API}/videos?part=status&id={','.join(vids)}", tok)
        for v in vres.get("items", []):
            pa = v.get("status", {}).get("publishAt")
            if pa:
                dt_jst = dt.datetime.fromisoformat(pa.replace("Z", "+00:00")).astimezone(JST)
                taken_dates.add((dt_jst.date(), dt_jst.strftime("%H:%M")))

    hh, mm = [int(x) for x in hour_jst.split(":")]
    now_jst = dt.datetime.now(JST)
    for add_days in range(0, 30):
        cand_date = (now_jst + dt.timedelta(days=add_days)).date()
        cand_dt = dt.datetime(cand_date.year, cand_date.month, cand_date.day, hh, mm, tzinfo=JST)
        if cand_dt <= now_jst + dt.timedelta(minutes=45):
            continue
        if (cand_date, hour_jst) not in taken_dates:
            return cand_dt.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    raise RuntimeError("30日以内に空き予約枠が見つかりませんでした")


def ship_one(ep_json: Path, publish_at_utc: str | None, hook_pattern: str):
    spec = json.loads(ep_json.read_text(encoding="utf-8"))
    slug = spec["slug"]
    genre = spec.get("genre") or CHANNEL_NAME_TO_GENRE[spec["channel"]]
    cfg = CHANNEL_CONFIGS[genre]

    # 1. 映像・音声・サムネ・Web軽量版をビルド
    render_episode(str(ep_json))
    master_mp4 = BASE_DIR / "out" / f"{slug}.mp4"

    # 2. YouTube 誤爆防止照合 & 空き枠予約アップロード
    tok = get_access_token(cfg["token_path"])
    ch = yt_get(f"{API}/channels?part=id,snippet,contentDetails&mine=true", tok)["items"][0]
    assert ch["id"] == cfg["channel_id"], f"誤爆防止停止: {ch['id']} != {cfg['channel_id']}"
    uploads_pl = ch["contentDetails"]["relatedPlaylists"]["uploads"]

    target_utc = publish_at_utc or find_next_free_slot_utc(tok, uploads_pl, cfg["default_hour_jst"])
    title = spec.get("youtube_title") or f"【{spec['scenes'][0]['telop'].rstrip('？?')}？】{spec['book']['rightHeading'].split('　')[-1]} #shorts"
    source_line = spec["scenes"][4].get("credit", spec["study"]["author"])
    desc = (
        f"{spec['scenes'][0]['speech']}\n"
        f"{spec['scenes'][2]['speech']}\n\n"
        f"▼ 動画にしてほしい「なぜ？」の投函（名前不要）はこちら\n{PORTAL_URL}\n\n"
        f"▼ 出典・参考資料\n・{source_line} ({spec['study']['journal']})\n\n"
        f"#shorts #なぜ #{cfg['channel_title'].split('【')[0]}"
    )

    body = {
        "snippet": {
            "title": title[:100],
            "description": desc,
            "tags": ["shorts", "なぜ", "雑学", cfg["channel_title"].split("【")[0]],
            "categoryId": cfg["category_id"],
            "defaultLanguage": "ja",
            "defaultAudioLanguage": "ja",
        },
        "status": {
            "privacyStatus": "private",
            "publishAt": target_utc,
            "selfDeclaredMadeForKids": False,
        },
    }
    size = master_mp4.stat().st_size
    init_req = urllib.request.Request(
        "https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status&notifySubscribers=true",
        data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
        method="POST",
        headers={
            "Authorization": f"Bearer {tok}",
            "Content-Type": "application/json; charset=utf-8",
            "X-Upload-Content-Length": str(size),
            "X-Upload-Content-Type": "video/mp4",
        },
    )
    with urllib.request.urlopen(init_req, timeout=30) as r:
        up_url = r.headers["Location"]

    with master_mp4.open("rb") as f:
        put_req = urllib.request.Request(up_url, data=f, method="PUT", headers={"Content-Length": str(size), "Content-Type": "video/mp4"})
        vid = json.loads(urllib.request.urlopen(put_req, timeout=180).read())["id"]

    # 読み戻し検証
    rb = yt_get(f"{API}/videos?part=snippet,status&id={vid}", tok)["items"][0]
    assert rb["status"].get("privacyStatus") == "private" and rb["status"].get("publishAt", "")[:16] == target_utc[:16]

    # 3. 監視台帳へ自動登録
    cat = bootstrap_catalog_if_needed()
    next_num = max((v["num"] for v in cat["videos"]), default=0) + 1
    cat["videos"].append({
        "num": next_num,
        "slug": slug,
        "genre": genre,
        "hook_pattern": hook_pattern,
        "q": spec["scenes"][0]["telop"].rstrip("？?"),
        "sub": spec["scenes"][2]["telop"],
        "lead": spec["scenes"][3]["speech"],
        "sources": f"{spec['study']['author']} ({spec['study']['journal']})",
        "video_id": vid,
        "title": title[:100],
        "created_date": dt.datetime.now(JST).strftime("%Y.%m.%d"),
        "scheduled_publish_utc": rb["status"]["publishAt"],
        "privacy_status": "private",
        "views": 0,
        "likes": 0,
        "comments": 0,
        "views_per_hour": 0.0,
        "last_checked_jst": dt.datetime.now(JST).strftime("%Y-%m-%d %H:%M:%S"),
    })
    CATALOG_FILE.write_text(json.dumps(cat, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[SHIPPED] {cfg['channel_title']} -> https://youtu.be/{vid} (Scheduled: {target_utc})")


def main():
    ap = argparse.ArgumentParser(description="新作ビルド → YouTube予約 → 監視台帳登録 → サイト自動公開 を一括実行")
    ap.add_argument("episodes", nargs="+", type=Path)
    ap.add_argument("--publish-at-utc", default=None, help="省略時はチャンネルの次の空き枠を自動選択")
    ap.add_argument("--pattern", default="競合上位×一次資料型", help="PDCA比較用の切り口ラベル")
    args = ap.parse_args()

    for ep in args.episodes:
        ship_one(ep, args.publish_at_utc, args.pattern)

    # 4. サイト自動公開 & PDCA作戦盤更新
    cmd_sync_site(push=True)
    cmd_pdca()


if __name__ == "__main__":
    main()
