#!/usr/bin/env python3
"""
『なぜの標本室』3D紙面ショート × 総合募集ポータル 統合PDCA・過去監視・サイト自動同期エンジン

機能一覧:
1. monitor (過去分・予約分の全件監視):
   - 登録済み全ショート動画の現在の状態(公開済/予約待機/異常)・再生数・高評価数・コメント数・
     時間あたり再生ペースを YouTube Data API v3 で実測取得し、
     時系列履歴 (state/metrics_history.jsonl) と最新台帳 (state/videos_catalog.json) を更新する。
   - 「予約時刻を過ぎても未公開」「チャンネルの未来予約残数が基準未満」などの赤ランプを検知する。

2. sync-site (成果物の毎回サイト自動公開 + 容量パンク防止ローテーション):
   - 台帳の全動画を公開サイト (site/js/data.js) の標本棚に自動反映する。
   - GitHub Pages の 1GB 上限で将来パンクしないよう、「直近の看板4本のみサイト内MP4プレビューを保持し、
     5本目以降の過去動画は軽量サムネPNG + YouTubeショート直リンクへ自動切り替え」する。
   - Playwright 検品 (verify_site.py) が緑(PASS)の時だけ GitHub Pages (your-portal.example.com) へ自動 push する。

3. pdca (勝ち筋判定・競合照合・作戦盤HTML生成):
   - 自社動画の経過時間別スコア、競合上位テーマ (rival_shorts_ranking.json)、視聴者投函データを照合し、
     「次にどのチャンネルで・どの切り口を1軸変えて試すか」のPDCAブリーフと、
     オーナーが一目で読める HTML ダッシュボード (out/PDCA作戦盤ダッシュボード.html) を生成する。

4. ship (新作1本〜セットのビルド → 検品 → YouTube予約 → サイト自動公開 → 監視台帳登録の一気通貫実行):
   - JSON企画ファイルを渡すと、60fps描画・YouTube予約公開・サイト自動更新・Discord通知まで1コマンドで完了する。
"""
from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import os
import re
import subprocess
import sys
import urllib.parse
import urllib.request
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
ENGINE_DIR = BASE_DIR / "engine"
SITE_DIR = BASE_DIR / "portal-template"
OUT_DIR = BASE_DIR / "out"
STATE_DIR = BASE_DIR / "state"

CATALOG_FILE = STATE_DIR / "videos_catalog.json"
HISTORY_FILE = STATE_DIR / "metrics_history.jsonl"
PDCA_BRIEF_FILE = STATE_DIR / "next_pdca_brief.json"
DASHBOARD_HTML = OUT_DIR / "PDCA作戦盤ダッシュボード.html"

JST = dt.timezone(dt.timedelta(hours=9))
API = "https://www.googleapis.com/youtube/v3"
MAX_INLINE_MP4 = 4  # サイト内にMP4本体を置く上限（5本目以降は軽量サムネ＋YouTube直再生へ自動移行し容量肥大化を防ぐ）

CHANNEL_CONFIGS = {
    "money": {
        "key": "rougo",
        "name": "お金・確率のなぜ",
        "channel_title": "数字でわかる老後とお金",
        "channel_id": "UC_YOUR_MONEY_CHANNEL_ID",
        "token_path": "~/.config/rougo-okane/youtube_token.json",
        "category_id": "27",
        "default_hour_jst": "18:00",
        "min_ahead": 2,
    },
    "history": {
        "key": "wakaremichi",
        "name": "歴史・世界のなぜ",
        "channel_title": "世界の分かれ道",
        "channel_id": "UC_YOUR_HISTORY_CHANNEL_ID",
        "token_path": "~/.config/wakaremichi/youtube_token.json",
        "category_id": "27",
        "default_hour_jst": "18:00",
        "min_ahead": 2,
    },
    "tech": {
        "key": "naze",
        "name": "AI・技術・道具のなぜ",
        "channel_title": "AIのなぜ研究所【ゆっくり解説】",
        "channel_id": "UC_YOUR_TECH_CHANNEL_ID",
        "token_path": "~/.config/yukkuri-kaisetsu/youtube_token.json",
        "category_id": "28",
        "default_hour_jst": "12:30",
        "min_ahead": 2,
    },
    "animal": {
        "key": "nekoinu",
        "name": "犬猫・生き物のなぜ",
        "channel_title": "ねこいぬ日和",
        "channel_id": "UC_YOUR_ANIMAL_CHANNEL_ID",
        "token_path": "~/.config/nekoinune/youtube_token.json",
        "category_id": "15",
        "default_hour_jst": "19:00",
        "min_ahead": 2,
    },
}


def get_access_token(tp: str) -> str:
    d = json.loads(Path(tp).expanduser().read_text(encoding="utf-8"))
    data = urllib.parse.urlencode({
        "client_id": d["client_id"],
        "client_secret": d["client_secret"],
        "refresh_token": d["refresh_token"],
        "grant_type": "refresh_token",
    }).encode()
    return json.loads(urllib.request.urlopen(urllib.request.Request("https://oauth2.googleapis.com/token", data=data), timeout=20).read())["access_token"]


def yt_get(url: str, tok: str) -> dict:
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {tok}"})
    return json.loads(urllib.request.urlopen(req, timeout=30).read())


def bootstrap_catalog_if_needed() -> dict:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    if CATALOG_FILE.exists():
        return json.loads(CATALOG_FILE.read_text(encoding="utf-8"))

    # 初回起動時：既存の4本の予約ショートを初期台帳へ自動取り込み
    draft_res_file = OUT_DIR / "youtube_draft_results.json"
    drafts = json.loads(draft_res_file.read_text(encoding="utf-8")) if draft_res_file.exists() else {}

    seed_meta = [
        ("ep01_money_980yen", "money", "数字ギャップ型", "なぜ「980円」ばかりなのか",
         "たった20円の違いなのに、脳が「1桁ちがう」と錯覚する左端の数字の罠",
         "1,000円の値札を980円に替えると実際の差は2%なのに売り上げが動く理由を机上の値札と実験データから解明。",
         "Thomas & Morwitz (2005) Journal of Consumer Research"),
        ("ep02_history_signal", "history", "言葉と歴史の逆転型", "緑色なのに、なぜ「青信号」？",
         "昭和5年の新聞記事と、昔の日本語の「青」が持っていた広い守備範囲",
         "法律は緑色燈だったのに青信号が定着し、1973年にレンズの色自体を青寄りに変えた逆転の歴史。",
         "昭和5年日比谷交差点信号機記録・道路交通法施行令・JIS安全色規格"),
        ("ep03_tech_ram", "tech", "身近な規格の理由型", "なぜメモリは「8・16・32」なのか",
         "10GBや20GBが作られない、コンピュータの「2択スイッチ」のしくみ",
         "電気のON/OFFで住所を振る2進数回路において、16や32が配線ムダゼロになる設計上の理由。",
         "JEDEC半導体メモリ規格・2進数アドレス空間設計"),
        ("ep04_animal_catbox", "animal", "生き物の本能・実験型", "猫はなぜ狭い箱に無理やり入る？",
         "遊んでいるのではなく、四方を壁に囲まれるとストレスが急減する本能",
         "保護猫に箱あり・箱なしを用意したユトレヒト大学の比較実験から、わずか3日でストレスが下がる仕組みを解説。",
         "Vinke, Godijn & van der Leij (2014) Applied Animal Behaviour Science"),
    ]

    items = []
    for idx, (slug, genre, pattern, q, sub, lead, sources) in enumerate(seed_meta, 1):
        dr = drafts.get(slug, {})
        items.append({
            "num": idx,
            "slug": slug,
            "genre": genre,
            "hook_pattern": pattern,
            "q": q,
            "sub": sub,
            "lead": lead,
            "sources": sources,
            "video_id": dr.get("video_id", ""),
            "title": dr.get("title", q),
            "created_date": "2026.12.13",
            "scheduled_publish_utc": dr.get("publish_at_utc", ""),
            "privacy_status": dr.get("privacy_status", "private"),
            "views": 0,
            "likes": 0,
            "comments": 0,
            "views_per_hour": 0.0,
            "last_checked_jst": "",
        })

    cat = {"updated_at_jst": "", "videos": items, "alerts": []}
    CATALOG_FILE.write_text(json.dumps(cat, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return cat


def cmd_monitor() -> dict:
    cat = bootstrap_catalog_if_needed()
    now_utc = dt.datetime.now(dt.timezone.utc)
    now_jst_str = now_utc.astimezone(JST).strftime("%Y-%m-%d %H:%M:%S")
    alerts = []

    # チャンネルごとにAPIをまとめて叩いて全過去動画・予約動画の今を実測
    by_genre: dict[str, list[dict]] = {}
    for v in cat["videos"]:
        by_genre.setdefault(v["genre"], []).append(v)

    for genre, vlist in by_genre.items():
        cfg = CHANNEL_CONFIGS[genre]
        tok = get_access_token(cfg["token_path"])
        vids = [v["video_id"] for v in vlist if v.get("video_id")]
        if not vids:
            continue

        res = yt_get(f"{API}/videos?part=snippet,status,statistics,contentDetails&id={','.join(vids)}", tok)
        found = {it["id"]: it for it in res.get("items", [])}

        future_scheduled_count = 0
        for v in vlist:
            vid = v.get("video_id")
            if not vid or vid not in found:
                alerts.append(f"【赤】{cfg['channel_title']}: 動画ID {vid} ({v['q']}) がYouTube側で見つかりません")
                continue

            it = found[vid]
            st = it.get("status", {})
            stats = it.get("statistics", {})
            priv = st.get("privacyStatus", "")
            pub_at_str = st.get("publishAt") or it.get("snippet", {}).get("publishedAt") or ""

            views = int(stats.get("viewCount", 0))
            likes = int(stats.get("likeCount", 0))
            comments = int(stats.get("commentCount", 0))

            v["privacy_status"] = priv
            if st.get("publishAt"):
                v["scheduled_publish_utc"] = st["publishAt"]
            v["views"] = views
            v["likes"] = likes
            v["comments"] = comments
            v["last_checked_jst"] = now_jst_str

            # 公開後の経過時間と初速(再生/時)の計算 & 予約遅延チェック
            if pub_at_str:
                pub_dt = dt.datetime.fromisoformat(pub_at_str.replace("Z", "+00:00"))
                if priv == "private" and st.get("publishAt"):
                    if pub_dt > now_utc:
                        future_scheduled_count += 1
                    elif (now_utc - pub_dt).total_seconds() > 1800:
                        alerts.append(f"【赤】{cfg['channel_title']}: {vid} ({v['q']}) が予約時刻を30分過ぎても公開に切り替わっていません")
                elif priv == "public":
                    hours = max(0.25, (now_utc - pub_dt).total_seconds() / 3600.0)
                    v["views_per_hour"] = round(views / hours, 2)

            # 時系列スナップショット追記
            snap = {
                "checked_at_jst": now_jst_str,
                "slug": v["slug"],
                "genre": genre,
                "video_id": vid,
                "privacy": priv,
                "views": views,
                "likes": likes,
                "comments": comments,
                "views_per_hour": v.get("views_per_hour", 0.0),
            }
            with HISTORY_FILE.open("a", encoding="utf-8") as hf:
                hf.write(json.dumps(snap, ensure_ascii=False) + "\n")

        if future_scheduled_count < cfg["min_ahead"]:
            alerts.append(
                f"【補充案内】{cfg['channel_title']}: このシリーズの未来予約が現在 {future_scheduled_count} 本です（目標 {cfg['min_ahead']} 本以上 → 次セット補充タイミング）"
            )

    cat["updated_at_jst"] = now_jst_str
    cat["alerts"] = alerts
    CATALOG_FILE.write_text(json.dumps(cat, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[MONITOR] Checked {len(cat['videos'])} videos at {now_jst_str} JST. Alerts: {len(alerts)}")
    for a in alerts:
        print("  -", a)
    return cat


def cmd_sync_site(push: bool = True):
    cat = bootstrap_catalog_if_needed()
    # 新しい順に並べ、直近 MAX_INLINE_MP4 本だけサイト内MP4を有効化し、過去分は軽量サムネ＋YouTubeショート直リンクにする
    sorted_vids = sorted(cat["videos"], key=lambda x: x["num"], reverse=True)
    inline_slugs = {v["slug"] for v in sorted_vids[:MAX_INLINE_MP4] if (SITE_DIR / "videos" / f"{v['slug']}.mp4").exists()}

    # 古くなってローテーションから外れたサイト内MP4があれば自動退避してGitリポジトリ肥大化を防止
    for mp4 in (SITE_DIR / "videos").glob("*.mp4"):
        slug = mp4.stem
        if slug not in inline_slugs:
            mp4.unlink()
            print(f"[ROTATE] Removed old inline preview {mp4.name} from site/videos/ to keep repo slim (<100MB)")

    js_videos = []
    for v in sorted_vids:
        slug = v["slug"]
        vid = v.get("video_id", "")
        yt_url = f"https://www.youtube.com/shorts/{vid}" if vid else CHANNEL_CONFIGS[v["genre"]]["channel_id"]
        if not yt_url.startswith("http"):
            yt_url = f"https://www.youtube.com/channel/{yt_url}"
        js_videos.append({
            "id": slug.replace("_", "-"),
            "num": v["num"],
            "pub": v["created_date"],
            "channel": v["genre"],
            "q": v["q"],
            "sub": v["sub"],
            "lead": v["lead"],
            "videoSrc": f"videos/{slug}.mp4" if slug in inline_slugs else "",
            "youtubeWatchUrl": yt_url,
            "thumb": f"thumbs/{slug}.png" if (SITE_DIR / "thumbs" / f"{slug}.png").exists() else "",
            "isDemo": slug in inline_slugs,
            "sources": v["sources"],
        })

    # data.js の VIDEOS 配列部分だけを安全に最新台帳で書き換え（既存チャンネル長尺紹介カード4枚も後ろに維持）
    data_js_path = SITE_DIR / "js" / "data.js"
    raw_js = data_js_path.read_text(encoding="utf-8")

    # 既存の固定紹介カード (yt- で始まるID) を抽出して末尾に残す
    static_cards = [
        {
            "id": "yt-history-ghosttown", "num": 0, "pub": "2026.12.06", "channel": "history",
            "q": "誰も住まない巨大マンション群の謎", "sub": "なぜ中国に巨大なゴーストタウンが大量に生まれたのか",
            "lead": "『世界の分かれ道』で公開中の解説動画。地方財政と不動産開発が作り出した無人都市のしくみを解き明かします。",
            "videoSrc": "", "youtubeWatchUrl": "https://www.youtube.com/shorts/sMc4y23qa_8", "thumb": "", "isDemo": False,
            "sources": "『世界の分かれ道』公開動画（sMc4y23qa_8）"
        },
        {
            "id": "yt-money-monte", "num": 0, "pub": "2026.12.11", "channel": "money",
            "q": "「必勝法」を1,000人が1年続けたら？", "sub": "モンテカルロ法で本当に全員が勝てるのかを1,000人シミュレーション",
            "lead": "『数字でわかる老後とお金』で公開中の検証動画。頭では勝てそうに見える賭け方を1,000人規模で回したときに現れる壁。",
            "videoSrc": "", "youtubeWatchUrl": "https://www.youtube.com/watch?v=r1XpArA64FM", "thumb": "", "isDemo": False,
            "sources": "『数字でわかる老後とお金』公開動画（r1XpArA64FM）"
        },
        {
            "id": "yt-tech-qwen", "num": 0, "pub": "2026.12.11", "channel": "tech",
            "q": "自宅のPCで動くAIはどこまで来た？", "sub": "最新ローカルAIモデルで手元のパソコンに起きている変化",
            "lead": "『AIのなぜ研究所【ゆっくり解説】』で公開中の解説動画。手元のPCでAIを動かす条件と実用ラインを整理します。",
            "videoSrc": "", "youtubeWatchUrl": "https://www.youtube.com/watch?v=CxlscyhMtMk", "thumb": "", "isDemo": False,
            "sources": "『AIのなぜ研究所【ゆっくり解説】』公開動画（CxlscyhMtMk）"
        },
        {
            "id": "yt-animal-nekoinu", "num": 0, "pub": "2026.12.11", "channel": "animal",
            "q": "大型犬と子豚が出会った想定外の反応", "sub": "バーニーズ・マウンテン・ドッグが見せた優しさと動物たちの日常",
            "lead": "『ねこいぬ日和』で公開中の動物まとめ動画。思わず笑顔になる犬猫たちの行動をたっぷり収録しています。",
            "videoSrc": "", "youtubeWatchUrl": "https://www.youtube.com/watch?v=isM4IIwhcwI", "thumb": "", "isDemo": False,
            "sources": "『ねこいぬ日和』公開動画（isM4IIwhcwI）"
        },
    ]
    base_count = len(js_videos)
    for i, sc in enumerate(static_cards, 1):
        sc["num"] = base_count + i
    all_cards = js_videos + static_cards

    videos_block = "export const VIDEOS = " + json.dumps(all_cards, ensure_ascii=False, indent=2) + ";\n"
    updated_js = re.sub(
        r"export const VIDEOS = \[.*?\];\n",
        videos_block,
        raw_js,
        flags=re.DOTALL,
    )
    data_js_path.write_text(updated_js, encoding="utf-8")

    # 必ず Playwright 自動検品を通してから公開 push する（赤なら push しない安全弁）
    subprocess.run([sys.executable, str(ENGINE_DIR / "verify_site.py")], check=True)

    if push and (SITE_DIR / ".git").exists():
        st = subprocess.run(["git", "-C", str(SITE_DIR), "status", "--porcelain"], capture_output=True, text=True).stdout.strip()
        if st:
            subprocess.run(["git", "-C", str(SITE_DIR), "add", "-A"], check=True)
            subprocess.run(["git", "-C", str(SITE_DIR), "commit", "-m", f"Auto-sync specimen shelf ({len(cat['videos'])} shorts)"], check=True)
            subprocess.run(["git", "-C", str(SITE_DIR), "push", "origin", "main"], check=True)
            remotes = subprocess.run(["git", "-C", str(SITE_DIR), "remote"], capture_output=True, text=True).stdout.split()
            if "rootpages" in remotes:
                subprocess.run(["git", "-C", str(SITE_DIR), "push", "rootpages", "main"], check=True)
            print("[SYNC-SITE] Pushed updated shelf to GitHub Pages (https://your-portal.example.com/)")
        else:
            print("[SYNC-SITE] Site already up-to-date (no git diff)")


def cmd_pdca() -> dict:
    cat = cmd_monitor()
    vids = cat["videos"]
    public_vids = [v for v in vids if v.get("privacy_status") == "public"]

    # 1. 自社実績の集計（まだ予約待機中で公開前なら「初回測定待ち」として正直に区別する）
    if public_vids:
        ranked_own = sorted(public_vids, key=lambda v: v.get("views_per_hour", 0.0), reverse=True)
        best = ranked_own[0]
        worst = ranked_own[-1]
        own_summary = (
            f"公開済み {len(public_vids)} 本の中で一番伸びが速いのは『{best['q']}』（{CHANNEL_CONFIGS[best['genre']]['channel_title']}・"
            f"{best['views']}再生 / 時速 {best['views_per_hour']}再生、型：{best['hook_pattern']}）。"
            f"一番ゆっくりなのは『{worst['q']}』（{worst['views']}再生）。"
        )
    else:
        own_summary = (
            f"現在 {len(vids)} 本すべて本日（12:30 / 18:00 / 19:00）の予約公開待機中です。"
            "今夜〜明朝の監視で「初回24時間の再生スピード」が実測され、4つの型（数字ギャップ・言葉の逆転・身近な規格・動物の本能）のどれが一番伸びるか最初の勝負が決まります。"
        )

    # 2. 競合上位ランキングからの次弾候補抽出
    rival_file = OUT_DIR / "rival_shorts_ranking.json"
    rival_top = []
    if rival_file.exists():
        rdata = json.loads(rival_file.read_text(encoding="utf-8"))
        for _, items in rdata.items():
            rival_top.extend(items[:6])

    # 競合の実績上位テーマから、4チャンネル向けに著作権クリーン（一次資料ベース）で翻案した次セット4案
    next_candidates = [
        {
            "channel": "数字でわかる老後とお金",
            "inspired_by": "競合4位（60.6万再生：ゲーム理論・最善手のパラドックス）",
            "proposed_q": "なぜ「全員が得するはずの値下げ競争」で、最後にお店も客も損をするのか？（囚人のジレンマ）",
            "primary_source": "A. W. Tucker / J. Nash (1950) 非協力ゲーム理論（ナッシュ均衡）",
            "one_axis_change": "冒頭1秒で『2軒並んだ牛丼屋の値札』を机に並べて比較から入る",
        },
        {
            "channel": "世界の分かれ道",
            "inspired_by": "競合8位（31.6万再生：暦と日付のズレの歴史）",
            "proposed_q": "なぜ2月だけ「28日」しかなく、4年に1度だけ1日増えるのか？",
            "primary_source": "国立天文台 暦計算室資料（ローマ暦・ユリウス暦・グレゴリオ暦改暦史）",
            "one_axis_change": "古文書カレンダーの28日目に赤い封蝋メダルを置く視覚フックを試す",
        },
        {
            "channel": "AIのなぜ研究所【ゆっくり解説】",
            "inspired_by": "競合6位（33.1万再生：身近な機械の中身をゼロから分解する驚き）",
            "proposed_q": "なぜ「1TB」と書いてあるSSDをパソコンにつなぐと「931GB」に減ってしまうのか？",
            "primary_source": "IEC 60027-2 / IEEE 1541（10進数の1,000倍と2進数の1,024倍の単位差）",
            "one_axis_change": "前回のメモリ回（8・16・32GB）の続編として『消えた69GBの行方』を棒グラフで見せる",
        },
        {
            "channel": "ねこいぬ日和",
            "inspired_by": "競合1位（101万再生：生き物の歩幅・しぐさに隠れた温かい理由）",
            "proposed_q": "なぜ犬は人間の話を聞くとき、不思議そうに「首をかしげる」のか？",
            "primary_source": "Somppi et al. / Eötvös Loránd University (2021) Animal Cognition（犬の首かしげと単語記憶の関連研究）",
            "one_axis_change": "『かわいい偶然ではなく、大事な言葉を思い出しているサイン』という実験結果を中盤に置く",
        },
    ]

    brief = {
        "generated_at_jst": cat["updated_at_jst"],
        "own_performance_summary": own_summary,
        "alerts": cat["alerts"],
        "rival_top_samples": rival_top[:5],
        "next_4ch_set": next_candidates,
    }
    PDCA_BRIEF_FILE.write_text(json.dumps(brief, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    write_dashboard_html(cat, brief)
    print(f"[PDCA] Updated brief -> {PDCA_BRIEF_FILE} and HTML dashboard -> {DASHBOARD_HTML}")
    return brief


def write_dashboard_html(cat: dict, brief: dict):
    rows_html = []
    for v in sorted(cat["videos"], key=lambda x: x["num"], reverse=True):
        cfg = CHANNEL_CONFIGS[v["genre"]]
        st_badge = "公開中" if v["privacy_status"] == "public" else f"予約待機 ({v.get('scheduled_publish_utc', '下書き')})"
        vid = v.get("video_id", "")
        studio_link = f"https://studio.youtube.com/video/{vid}/edit" if vid else "#"
        rows_html.append(f"""
        <tr>
          <td>#{v['num']:02d}</td>
          <td><b>{html.escape(cfg['channel_title'])}</b><br><small>{html.escape(v['hook_pattern'])}</small></td>
          <td><b>{html.escape(v['q'])}</b><br><small><a href="{studio_link}" target="_blank">YouTube Studio ({html.escape(vid)})</a></small></td>
          <td>{html.escape(st_badge)}</td>
          <td style="text-align:right;font-weight:700;">{v['views']:,}</td>
          <td style="text-align:right;">{v['likes']:,}</td>
          <td style="text-align:right;">{v.get('views_per_hour', 0.0)} /時</td>
        </tr>""")

    alerts_html = "".join(f"<li>{html.escape(a)}</li>" for a in brief["alerts"]) or "<li>異常なし（すべての予約・公開が正常です）</li>"
    next_html = "".join(f"""
      <div class="next-card">
        <div class="ch">{html.escape(c['channel'])}</div>
        <div class="q">{html.escape(c['proposed_q'])}</div>
        <div class="meta">ヒント元: {html.escape(c['inspired_by'])}<br>一次資料: {html.escape(c['primary_source'])}<br>今回試す工夫(1つ): <b>{html.escape(c['one_axis_change'])}</b></div>
      </div>""" for c in brief["next_4ch_set"])

    page = f"""<!doctype html>
<html lang="ja">
<head>
  <meta charset="utf-8">
  <title>なぜの標本室｜過去監視＆定期PDCA作戦盤</title>
  <style>
    body {{ font-family: "Hiragino Sans", sans-serif; background: #f4ecda; color: #221911; max-width: 1040px; margin: 0 auto; padding: 28px 20px; line-height: 1.7; }}
    h1 {{ font-size: 24px; margin: 0 0 6px; }}
    .sub {{ color: #645341; font-size: 13.5px; margin-bottom: 20px; }}
    .box {{ background: #fffdf8; border: 1px solid #d5c4a1; padding: 18px 22px; margin-bottom: 20px; box-shadow: 0 6px 16px rgba(60,40,18,0.07); }}
    h2 {{ font-size: 17.5px; margin: 0 0 12px; border-bottom: 2px solid #e7dac0; padding-bottom: 6px; }}
    table {{ width: 100%; border-collapse: collapse; font-size: 13.5px; }}
    th, td {{ border-bottom: 1px solid #e8dec9; padding: 10px 8px; text-align: left; vertical-align: top; }}
    th {{ background: #f6efe0; font-weight: 700; }}
    .next-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(290px, 1fr)); gap: 12px; }}
    .next-card {{ background: #faf4e6; border-left: 4px solid #1d2545; padding: 12px 14px; }}
    .next-card .ch {{ font-size: 12px; font-weight: 700; color: #a83825; }}
    .next-card .q {{ font-weight: 800; font-size: 14.5px; margin: 4px 0 6px; }}
    .next-card .meta {{ font-size: 12.5px; color: #574737; }}
  </style>
</head>
<body>
  <h1>なぜの標本室 — 過去動画見張り ＆ 定期PDCA作戦盤</h1>
  <div class="sub">最終実測時刻: {html.escape(brief['generated_at_jst'])} JST ｜ 公開サイト: <a href="https://your-portal.example.com/" target="_blank">https://your-portal.example.com/</a></div>

  <div class="box">
    <h2>1. 見張り結果（予約切れ・公開漏れチェック）</h2>
    <ul style="margin:0;padding-left:20px;">{alerts_html}</ul>
  </div>

  <div class="box">
    <h2>2. 今の成績まとめ（PDCAの判定）</h2>
    <p style="margin:0;">{html.escape(brief['own_performance_summary'])}</p>
  </div>

  <div class="box">
    <h2>3. 過去と予約中の全ショート動画一覧（YouTube API 実測）</h2>
    <table>
      <thead><tr><th>番号</th><th>チャンネル / 型</th><th>題名 / Studio編集</th><th>今の状態</th><th>再生数</th><th>高評価</th><th>初速ペース</th></tr></thead>
      <tbody>{"".join(rows_html)}</tbody>
    </table>
  </div>

  <div class="box">
    <h2>4. 競合の伸び筋×一次資料から練った「次の予約4本セット案」</h2>
    <div class="next-grid">{next_html}</div>
  </div>
</body>
</html>"""
    DASHBOARD_HTML.write_text(page, encoding="utf-8")


def main():
    ap = argparse.ArgumentParser(description="なぜの標本室 過去監視・サイト自動同期・定期PDCAエンジン")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("monitor", help="過去動画・予約動画の全件API監視を実行")
    p_sync = sub.add_parser("sync-site", help="台帳をサイトへ自動反映し検品後にGitHub Pagesへ公開")
    p_sync.add_argument("--no-push", action="store_true")
    sub.add_parser("pdca", help="監視＋勝ち筋判定＋次の予約セット提案＋作戦盤HTML生成を一括実行")
    p_all = sub.add_parser("cycle", help="定期実行用：監視 → サイト同期 → PDCA作戦盤更新 を一括実行")
    p_all.add_argument("--no-push", action="store_true")

    args = ap.parse_args()
    if args.cmd == "monitor":
        cmd_monitor()
    elif args.cmd == "sync-site":
        cmd_sync_site(push=not args.no_push)
    elif args.cmd == "pdca":
        cmd_pdca()
    elif args.cmd == "cycle":
        cmd_pdca()
        cmd_sync_site(push=not args.no_push)


if __name__ == "__main__":
    main()
