/**
 * Google スプレッドシート受け取り用 Google Apps Script (無料・サーバー代0円)
 *
 * 【つなぎ方（3分）】
 * 1. 新しいGoogleスプレッドシートを開き、「拡張機能」→「Apps Script」を開く
 * 2. このコードを貼り付けて保存し、「デプロイ」→「新しいデプロイ」→種類「ウェブアプリ」
 *    （アクセスできるユーザー：全員）でデプロイ
 * 3. 発行されたURLを site/js/data.js の formWebhookUrl: "https://script.google.com/..." に貼るだけ！
 *    自動で「すべて」シートとジャンル別シート（money / history / tech / human）に振り分け保存されます。
 */
const DISCORD_WEBHOOK_URL = ""; // 任意：Discordの #📮発行待ち 等にも通知したい場合はWebhook URLを入れる

function doPost(e) {
  const ss = SpreadsheetApp.getActiveSpreadsheet();
  const data = JSON.parse(e.postData.contents || "{}");
  const row = [
    new Date(),
    data.channel || "auto",
    data.q || "",
    data.why || "",
    data.date || ""
  ];

  appendRowToSheet_(ss, "すべて", row);
  appendRowToSheet_(ss, "棚_" + (data.channel || "auto"), row);

  if (DISCORD_WEBHOOK_URL) {
    UrlFetchApp.fetch(DISCORD_WEBHOOK_URL, {
      method: "post",
      contentType: "application/json",
      payload: JSON.stringify({
        content: `📮 **新しい「なぜ？」が届きました** [${data.channel}]\n> ${data.q}\nきっかけ: ${data.why || "なし"}`
      })
    });
  }

  return ContentService
    .createTextOutput(JSON.stringify({ ok: true }))
    .setMimeType(ContentService.MimeType.JSON);
}

function appendRowToSheet_(ss, name, row) {
  let sheet = ss.getSheetByName(name);
  if (!sheet) {
    sheet = ss.insertSheet(name);
    sheet.appendRow(["受信日時", "チャンネル棚", "知りたいこと（なぜ？）", "きっかけ", "表示日"]);
  }
  sheet.appendRow(row);
}
