---
name: 3d-paper-shorts
description: 生WebGL 3Dミニチュア机ジオラマ＋Canvas 2D組版＋VOICEVOX 0円音声で1080x1920・60fpsの解説ショート動画と全ジャンル募集ポータルを企画JSONから量産・検品するスキル。
---

# 3D Paper Diorama Shorts Skill

## 手順

1. **企画リサーチと一次資料確認**
   - 視聴者募集フォームの投稿、または `python3 engine/rival_shorts_harvester.py <channel_url>` の上位テーマから「誰もが日常で疑問に思う問い」を1つ選ぶ。
   - 裏付けとなる学術論文・公的法令・技術規格を特定する。
2. **エピソードJSON作成 (`episodes/<slug>.json`)**
   - `tagLeft` / `tagRight`（対比カード2枚）、`coin`（立体メダル刻印）、`diffNote`（要点付箋）、`book`（開く専門書の左右組版ページ）、`study`（実験グラフ用紙）、`scenes`（全6シーンのナレーション・和紙帯テロップ・出典）を記述する。
3. **ビルドと目視検品**
   - `python3 engine/build_episode.py episodes/<slug>.json` を実行する。
   - 生成された `thumbs/<slug>.png` と MP4 ストリーム（`1080x1920`, `60fps`, `aac 44.1kHz`）を確認し、文字見切れ・影抜けが無いことを確認してから予約または公開へ回す。
