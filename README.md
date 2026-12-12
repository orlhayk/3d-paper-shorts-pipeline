# 3D Paper Diorama 60fps Shorts & Multi-Channel Portal Pipeline

Remotion や After Effects を使わず、**生 WebGL（3Dミニチュア机・窓枠ゴボ照明・平面射影落ち影・曲面でしなってめくれる本・立体六角鉛筆・10サンプル光学モーションブラー）＋ Canvas 2D 組版印刷 ＋ VOICEVOX ローカル音声（0円）** だけで、1080×1920・60fps の知的解説ショート動画と「読者参加型の全ジャンル募集ポータルサイト」を一気通貫で構築・量産するオープンソース・パイプラインです。

## 特長

1. **脱スライド紙芝居（3Dミニチュア机ジオラマ描画）**
   - 外部3Dライブラリ依存ゼロの単一 WebGL ステージ (`engine/stage3d_multi.html`)。
   - 木目の机、窓枠の斜め太陽光と落ち影、22分割曲面メッシュでしなりながら開く専門書、赤丸と蛍光マーカーに合わせて動く立体六角鉛筆、立ち上がる立体棒グラフをリアルタイム描画。
   - カメラ高速パン時は自動で10サブフレーム蓄積の光学モーションブラーを適用。
2. **JSON 1枚で全ジャンル・複数チャンネル量産（1本約45秒・API費用0円）**
   - `episodes/*.json` に6シーンのセリフと紙面テキストを書くだけで、`VOICEVOX` 音声合成・効果音（紙めくり音・硬貨音・筆記音）・環境BGM・YouTube投稿用マスターMP4・Web配信用軽量MP4（25MB以下）・サムネイルPNGを一括生成。
3. **「入口はひとつ、出口は複数専門チャンネル」の総合募集ポータル (`portal-template/`)**
   - トップ背景で3D標本カードが巡る WebGL ヒーローステージ、2本見比べ窓、おまかせ真鍮ダイヤル、名前不要の自動ジャンル仕分け＆受付消印フォーム、Googleスプレッドシート自動集計GASを同梱。
4. **競合ショート切り口リサーチャー (`engine/rival_shorts_harvester.py`)**
   - `yt-dlp` で参考チャンネルの再生数上位テーマを抽出し、「既に需要が証明されている問い」から一次資料ベースで独自企画を作るワークフローに対応。
5. **AIエージェント完全再現コンテキスト同梱**
   - `CLAUDE.md` / `AGENTS.md` / `skills/3d-paper-shorts/SKILL.md` により、Claude Code・Codex・Antigravity 等でフォルダを開くだけで同じ品質基準・検品手順を再現可能。

## クイックスタート

```bash
# 1. VOICEVOX Engine (localhost:50021) を起動した状態でエピソードをビルド
python3 engine/build_episode.py episodes/ep01_money_980yen.json

# 2. ポータルサイトのローカル検証 (Playwright)
python3 engine/verify_site.py

# 3. 参考チャンネルの伸びているショート切り口を調査
python3 engine/rival_shorts_harvester.py "https://www.youtube.com/@<target_channel>"
```

## ディレクトリ構成

- `CLAUDE.md` / `AGENTS.md` : AIエージェント用マスター設計・品質基準・失敗回避ルール
- `skills/3d-paper-shorts/SKILL.md` : エージェントに追加できる専用スキル定義
- `engine/` : 3D紙面レンダラー (`stage3d_multi.html`)、一括ビルダー (`build_episode.py`)、競合テーマ調査 (`rival_shorts_harvester.py`)
- `episodes/` : 4ジャンル（お金・歴史・技術・生き物）のサンプル企画JSON
- `portal-template/` : 全ジャンル募集＆専門チャンネル振り分けポータルサイト一式 ＋ スプレッドシート連携GAS
