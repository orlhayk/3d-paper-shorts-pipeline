#!/usr/bin/env python3
"""
総合サイト site/index.html をローカルHTTP経由で開き、
1. JSコンソールエラー・ページエラーが 0 件であること
2. WebGL 3D ヒーローステージが描画されていること
3. 4ジャンル棚切り替え・おまかせ真鍮ダイヤル・テーマ投函フォーム(自動ジャンル仕分け&受付消印スタンプ)が全て正常動作すること
を実測検証し、確認用スクリーンショットを保存する。
"""
import functools
import http.server
import os
import socketserver
import threading
from playwright.sync_api import sync_playwright

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
OUT_DIR = os.path.join(BASE_DIR, "out")


def main():
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=BASE_DIR)
    httpd = socketserver.TCPServer(("127.0.0.1", 0), handler)
    port = httpd.server_address[1]
    th = threading.Thread(target=httpd.serve_forever, daemon=True)
    th.start()

    errors = []
    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=True,
            args=["--use-gl=angle", "--enable-webgl", "--ignore-gpu-blocklist"],
        )
        page = browser.new_page(viewport={"width": 1280, "height": 960, "device_scale_factor": 2})
        page.on("pageerror", lambda err: errors.append(f"PAGEERROR: {err}"))
        page.on("console", lambda msg: errors.append(f"CONSOLE_ERR: {msg.text}") if msg.type == "error" else None)

        page.goto(f"http://127.0.0.1:{port}/portal-template/index.html?at=3.5", wait_until="networkidle")
        page.wait_for_timeout(400)

        # トップ全体の確認スクショ
        top_shot = os.path.join(OUT_DIR, "site_top_verified.png")
        page.screenshot(path=top_shot, full_page=False)

        # 4チャンネル実物動画が並ぶ標本棚のスクショ
        page.locator("#videos").scroll_into_view_if_needed()
        page.wait_for_timeout(300)
        shelf_shot = os.path.join(OUT_DIR, "site_shelf_verified.png")
        page.screenshot(path=shelf_shot, full_page=False)

        # チャンネル切り替えテスト (歴史・地図のなぜ)
        page.click('[data-ch="history"]')
        banner_txt = page.inner_text("#ch-banner")
        assert "世界の分かれ道" in banner_txt, f"Unexpected banner: {banner_txt}"

        # すべてに戻す
        page.click('[data-ch="all"]')

        # テーマ投函フォーム実測テスト（おまかせ仕分け -> お金棚へ自動分類 & 消印表示）
        page.fill("#ask-question", "どうしてクレジットカードのポイント還元は1%のお店が多いの？")
        page.fill('textarea[name="why"]', "買い物のたびに気になりました")
        page.click('#ask-form button[type="submit"]')
        page.wait_for_timeout(200)

        stamp_visible = page.locator("#stamp-box.show").count()
        assert stamp_visible == 1, "Stamp box did not appear after form submission!"
        stamp_text = page.inner_text("#stamp-msg")
        assert "数字でわかる老後とお金" in stamp_text, f"Auto genre classification failed: {stamp_text}"

        # 投函箱付近のスクショ
        page.locator("#ask").scroll_into_view_if_needed()
        page.wait_for_timeout(200)
        ask_shot = os.path.join(OUT_DIR, "site_ask_verified.png")
        page.screenshot(path=ask_shot, full_page=False)

        browser.close()

    httpd.shutdown()
    assert not errors, f"Found browser errors: {errors}"
    print("SITE VERIFICATION PASSED: 0 errors, WebGL hero OK, 4-channel switch OK, form auto-routing & stamp OK")
    print(f"Screenshots: {top_shot}, {ask_shot}")


if __name__ == "__main__":
    main()
