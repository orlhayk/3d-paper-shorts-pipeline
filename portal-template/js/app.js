import { SITE_CONFIG, CHANNELS, SISTER_CHANNELS, VIDEOS, INITIAL_SUBMISSIONS } from "./data.js";
import { mountHero3D } from "./hero3d.js";

const STORAGE_KEY = "naze_hyohon_submissions_v1";

// サムネイルが無い企画カードにも高精細な和紙図版ポスター(9:16)をCanvasで自動印刷
const thumbCache = new Map();
function getPosterDataUrl(video) {
  if (video.thumb) return video.thumb;
  if (thumbCache.has(video.id)) return thumbCache.get(video.id);

  const ch = CHANNELS.find((c) => c.id === video.channel) || CHANNELS[0];
  const cv = document.createElement("canvas");
  cv.width = 540;
  cv.height = 960;
  const g = cv.getContext("2d");

  // 背景の木机＋紙面
  const bg = g.createLinearGradient(0, 0, 540, 960);
  bg.addColorStop(0, "#2b1e13");
  bg.addColorStop(1, "#18120c");
  g.fillStyle = bg;
  g.fillRect(0, 0, 540, 960);

  // 窓からの斜め光
  g.fillStyle = "rgba(255, 222, 162, 0.13)";
  g.beginPath();
  g.moveTo(0, 120);
  g.lineTo(540, 340);
  g.lineTo(540, 740);
  g.lineTo(0, 520);
  g.closePath();
  g.fill();

  // 机の上の和紙シート
  g.save();
  g.translate(270, 485);
  g.rotate(-0.025);
  g.fillStyle = "rgba(0,0,0,0.42)";
  g.fillRect(-222, -372, 456, 756);
  g.fillStyle = "#f7efdd";
  g.fillRect(-228, -378, 456, 756);

  // 方眼
  g.strokeStyle = "rgba(110,80,42,0.12)";
  g.lineWidth = 1;
  for (let x = -204; x <= 204; x += 24) {
    g.beginPath(); g.moveTo(x, -354); g.lineTo(x, 354); g.stroke();
  }
  for (let y = -354; y <= 354; y += 24) {
    g.beginPath(); g.moveTo(-204, y); g.lineTo(204, y); g.stroke();
  }

  g.strokeStyle = ch.color;
  g.lineWidth = 3;
  g.strokeRect(-208, -358, 416, 716);

  // 標本図形モチーフ
  g.strokeStyle = ch.color;
  g.fillStyle = ch.color;
  g.lineWidth = 4;
  if (video.channel === "money") {
    g.strokeRect(-130, -170, 260, 125);
    g.font = "800 54px Georgia, serif";
    g.textAlign = "center";
    g.fillText("¥980", 0, -90);
  } else if (video.channel === "history") {
    g.beginPath(); g.arc(0, -105, 84, 0, Math.PI * 2); g.stroke();
    g.fillStyle = "#24876e";
    g.beginPath(); g.arc(0, -105, 32, 0, Math.PI * 2); g.fill();
  } else if (video.channel === "tech") {
    g.beginPath(); g.arc(0, -105, 82, 0, Math.PI * 2); g.stroke();
    g.beginPath();
    for (let k = 0; k < 6; k++) {
      const a = (k * Math.PI) / 3;
      const x = Math.cos(a) * 54, y = -105 + Math.sin(a) * 54;
      k === 0 ? g.moveTo(x, y) : g.lineTo(x, y);
    }
    g.closePath();
    g.stroke();
  } else {
    g.beginPath();
    for (let x = -140; x <= 140; x += 4) {
      const y = -105 + Math.sin(x * 0.08) * 48 * Math.cos(x * 0.02);
      x === -140 ? g.moveTo(x, y) : g.lineTo(x, y);
    }
    g.stroke();
  }

  // 和紙の帯タイトル
  g.fillStyle = ch.color;
  g.fillRect(-186, 36, 372, 54);
  g.fillStyle = "#f9f1df";
  g.font = "700 21px 'Hiragino Sans', sans-serif";
  g.textAlign = "center";
  g.fillText(`#${String(video.num).padStart(2, "0")}  ${ch.name}`, 0, 71);

  // 本文タイトル折り返し
  g.fillStyle = "#221911";
  g.font = "800 34px 'Hiragino Mincho ProN', 'Yu Mincho', serif";
  const chars = [...video.q];
  let line1 = chars.slice(0, 9).join("");
  let line2 = chars.slice(9, 18).join("");
  g.fillText(line1, 0, 155);
  if (line2) g.fillText(line2, 0, 202);

  g.restore();

  const url = cv.toDataURL("image/jpeg", 0.86);
  thumbCache.set(video.id, url);
  return url;
}

// 状態
let activeChannel = "all";
let activeView = "wall";
let activeSort = "new";
let searchQuery = "";
let pickPairIndex = 0;
let knobAngle = 0;

function todayStamp() {
  const d = new Date();
  return `${d.getFullYear()}.${String(d.getMonth() + 1).padStart(2, "0")}.${String(d.getDate()).padStart(2, "0")}`;
}

function getChannelMeta(id) {
  return CHANNELS.find((c) => c.id === id) || CHANNELS[0];
}

// 1. ヒーロー初期化
mountHero3D(document.getElementById("hero-stage"));

// 今日の日付を消印に反映
document.querySelectorAll("[data-today]").forEach((el) => {
  el.textContent = todayStamp();
});

// 2. チャンネル切り替えバー描画
const chGridEl = document.getElementById("ch-grid");
const chBannerEl = document.getElementById("ch-banner");

function renderChannels() {
  if (!chGridEl) return;
  const current = getChannelMeta(activeChannel);
  document.documentElement.style.setProperty("--active-accent", current.color);

  chGridEl.innerHTML = CHANNELS.map((c) => `
    <button type="button" class="ch-card ${c.id === activeChannel ? "active" : ""}"
            style="--ch-color: ${c.color}" data-ch="${c.id}">
      <span class="ch-badge">${c.badge}</span>
      <b>${c.name}</b>
      <span>${c.channelTitle}</span>
    </button>
  `).join("");

  chGridEl.querySelectorAll("[data-ch]").forEach((btn) => {
    btn.addEventListener("click", () => {
      activeChannel = btn.dataset.ch;
      pickPairIndex = 0;
      const formSel = document.getElementById("ask-channel");
      if (formSel) formSel.value = activeChannel === "all" ? "auto" : activeChannel;
      renderChannels();
      renderPickup();
      renderShelf();
      renderPromptChips();
    });
  });

  if (chBannerEl) {
    const isExternal = current.youtubeUrl.startsWith("http");
    const subLink = current.subYoutubeUrl
      ? `<a class="strip" href="${current.subYoutubeUrl}" target="_blank" rel="noopener"><i class="tri"></i><span>${current.subChannelTitle} も見る</span></a>`
      : "";
    chBannerEl.innerHTML = `
      <div class="ch-banner-info">
        <b>担当YouTubeチャンネル：${current.channelTitle}</b>
        <p>${current.desc}</p>
      </div>
      <div style="display:flex;gap:10px;flex-wrap:wrap;">
        <a class="strip" href="#ask"><span>このチャンネルに「なぜ？」を送る</span></a>
        ${subLink}
        <a class="strip navy" href="${current.youtubeUrl}" ${isExternal ? 'target="_blank" rel="noopener"' : ""}>
          <i class="tri"></i><span>${isExternal ? "YouTubeチャンネルを開く" : "下の動画一覧を見る"}</span>
        </a>
      </div>
    `;
  }
}

// 3. ピックアップ 2本見比べ窓
const duoEl = document.getElementById("pickup-duo");
function getFilteredVideos() {
  let list = VIDEOS.filter((v) => activeChannel === "all" || v.channel === activeChannel);
  if (searchQuery.trim()) {
    const q = searchQuery.trim().toLowerCase();
    list = list.filter((v) =>
      v.q.toLowerCase().includes(q) ||
      v.sub.toLowerCase().includes(q) ||
      v.lead.toLowerCase().includes(q)
    );
  }
  if (activeSort === "new") list.sort((a, b) => (a.pub < b.pub ? 1 : -1));
  else if (activeSort === "old") list.sort((a, b) => (a.pub < b.pub ? -1 : 1));
  else if (activeSort === "mix") list.sort((a, b) => ((a.num * 7) % 11) - ((b.num * 7) % 11));
  return list;
}

function renderPickup() {
  if (!duoEl) return;
  const pool = VIDEOS.filter((v) => activeChannel === "all" || v.channel === activeChannel);
  if (!pool.length) return;
  const a = pool[pickPairIndex % pool.length];
  const b = pool[(pickPairIndex + 1) % pool.length];
  const pair = pool.length === 1 ? [a] : [a, b];

  duoEl.innerHTML = pair.map((v) => {
    const ch = getChannelMeta(v.channel);
    const poster = getPosterDataUrl(v);
    return `
      <article class="pane">
        <div class="p-screen" data-open-video="${v.id}">
          <img src="${poster}" alt="${v.q}">
          <span class="play-badge">${v.videoSrc ? "▶ 60fps試作を再生" : "詳細と出典を見る"}</span>
        </div>
        <div class="p-text">
          <span class="p-meta">#${String(v.num).padStart(2, "0")} ・ ${v.pub} ・ ${ch.name}</span>
          <b class="p-q">${v.q}</b>
          <span class="p-lead">${v.lead}</span>
          <button type="button" class="strip navy" data-open-video="${v.id}">
            <i class="tri"></i><span>${v.videoSrc ? "この試作動画を再生する" : "企画と出典を見る"}</span>
          </button>
        </div>
      </article>
    `;
  }).join("");

  duoEl.querySelectorAll("[data-open-video]").forEach((el) => {
    el.addEventListener("click", () => openVideoModal(el.dataset.openVideo));
  });
}

const swapBtn = document.getElementById("btn-swap-pickup");
if (swapBtn) {
  swapBtn.addEventListener("click", () => {
    pickPairIndex += 2;
    renderPickup();
  });
}

// 4. 動画の棚 & 真鍮おまかせダイヤル
const shelfEl = document.getElementById("shelf-grid");
const countEl = document.getElementById("video-count");

function renderShelf(pickedId = null) {
  if (!shelfEl) return;
  const list = getFilteredVideos();
  if (countEl) countEl.textContent = `${list.length}`;
  shelfEl.dataset.view = activeView;

  shelfEl.innerHTML = list.map((v) => {
    const ch = getChannelMeta(v.channel);
    const poster = getPosterDataUrl(v);
    return `
      <article class="print ${pickedId === v.id ? "picked" : ""}" data-open-video="${v.id}" id="card-${v.id}">
        <span class="ph">
          <img src="${poster}" alt="${v.q}" loading="lazy">
          <span class="ch-pill" style="--pill-bg:${ch.color}">${ch.name}</span>
          ${v.isDemo ? '<span class="demo-pill">▶ 実物60fps試作</span>' : ""}
        </span>
        <span class="meta"><span>#${String(v.num).padStart(2, "0")}</span><span>${v.pub}</span></span>
        <b class="q">${v.q}</b>
        <span class="sub">${v.sub}</span>
      </article>
    `;
  }).join("");

  shelfEl.querySelectorAll("[data-open-video]").forEach((el) => {
    el.addEventListener("click", () => openVideoModal(el.dataset.openVideo));
  });
}

document.querySelectorAll("[data-view-btn]").forEach((btn) => {
  btn.addEventListener("click", () => {
    activeView = btn.dataset.viewBtn;
    document.querySelectorAll("[data-view-btn]").forEach((b) =>
      b.setAttribute("aria-checked", String(b.dataset.viewBtn === activeView))
    );
    renderShelf();
  });
});

document.querySelectorAll("[data-sort-btn]").forEach((btn) => {
  btn.addEventListener("click", () => {
    activeSort = btn.dataset.sortBtn;
    document.querySelectorAll("[data-sort-btn]").forEach((b) =>
      b.setAttribute("aria-checked", String(b.dataset.sortBtn === activeSort))
    );
    renderShelf();
  });
});

const findInput = document.getElementById("find-input");
if (findInput) {
  findInput.addEventListener("input", () => {
    searchQuery = findInput.value;
    renderShelf();
  });
}

const knobBtn = document.getElementById("knob-btn");
if (knobBtn) {
  knobBtn.addEventListener("click", () => {
    const list = getFilteredVideos();
    if (!list.length) return;
    knobAngle += 220 + Math.floor(Math.random() * 260);
    knobBtn.style.transform = `rotate(${knobAngle}deg)`;
    const pick = list[Math.floor(Math.random() * list.length)];
    renderShelf(pick.id);
    const card = document.getElementById(`card-${pick.id}`);
    if (card) card.scrollIntoView({ behavior: "smooth", block: "nearest", inline: "center" });
    setTimeout(() => openVideoModal(pick.id), 520);
  });
}

// 5. 動画再生モーダル
const modalEl = document.getElementById("video-modal");
const modalBodyEl = document.getElementById("modal-body");

function openVideoModal(id) {
  const v = VIDEOS.find((item) => item.id === id);
  if (!v || !modalEl || !modalBodyEl) return;
  const ch = getChannelMeta(v.channel);
  const poster = getPosterDataUrl(v);

  modalBodyEl.innerHTML = `
    <div class="modal-video-wrap">
      ${
        v.videoSrc
          ? `<video src="${v.videoSrc}" poster="${poster}" controls autoplay playsinline></video>`
          : `<img src="${poster}" alt="${v.q}">`
      }
    </div>
    <div>
      <span class="qtag" style="margin-bottom:12px;"><i>Q</i><span>${ch.channelTitle} ・ #${String(v.num).padStart(2, "0")}</span></span>
      <h3 style="margin:6px 0 10px;font:800 24px/1.35 var(--font-serif);">${v.q}</h3>
      <p style="margin:0 0 14px;font-weight:700;color:var(--ink-sub);">${v.sub}</p>
      <p style="margin:0 0 16px;font-size:14.5px;">${v.lead}</p>
      <div style="padding:12px 14px;background:var(--slip);font-size:12.5px;margin-bottom:18px;">
        <b>主な出典・参考資料：</b><br>${v.sources}
      </div>
      <div style="display:flex;gap:10px;flex-wrap:wrap;">
        ${
          v.youtubeWatchUrl
            ? `<a class="strip navy" href="${v.youtubeWatchUrl}" target="_blank" rel="noopener"><i class="tri"></i><span>YouTubeで見る（${ch.channelTitle}）</span></a>`
            : ""
        }
        <a class="strip" href="#ask" id="modal-ask-similar"><span>関連する「なぜ？」を応募する</span></a>
        <button type="button" class="strip" id="modal-close-btn"><span>閉じる</span></button>
      </div>
    </div>
  `;
  modalEl.classList.add("open");
  document.getElementById("modal-close-btn")?.addEventListener("click", closeModal);
  document.getElementById("modal-ask-similar")?.addEventListener("click", closeModal);
}

function closeModal() {
  if (!modalEl) return;
  const vid = modalEl.querySelector("video");
  if (vid) vid.pause();
  modalEl.classList.remove("open");
}

modalEl?.addEventListener("click", (e) => {
  if (e.target === modalEl) closeModal();
});
window.addEventListener("keydown", (e) => {
  if (e.key === "Escape") closeModal();
});

// 6. みんなの「なぜ？」全ジャンル募集フォーム
const chipsEl = document.getElementById("prompt-chips");
function renderPromptChips() {
  if (!chipsEl) return;
  const ch = getChannelMeta(activeChannel);
  chipsEl.innerHTML = ch.examples.map((ex) =>
    `<button type="button" class="chip" data-example="${ex}">例：${ex}</button>`
  ).join("");
  chipsEl.querySelectorAll("[data-example]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const qField = document.getElementById("ask-question");
      if (qField) {
        qField.value = btn.dataset.example;
        qField.focus();
      }
    });
  });
}

function loadSubmissions() {
  try {
    const saved = JSON.parse(localStorage.getItem(STORAGE_KEY) || "[]");
    return [...saved, ...INITIAL_SUBMISSIONS];
  } catch {
    return INITIAL_SUBMISSIONS;
  }
}

function renderInboxPreview() {
  const box = document.getElementById("inbox-preview");
  if (!box) return;
  const items = loadSubmissions().slice(0, 6);
  box.innerHTML = items.map((item) => {
    const ch = getChannelMeta(item.channel === "auto" ? "all" : item.channel);
    return `
      <div class="slip-item">
        <small>${ch.name} ・ ${item.date}</small>
        <div>${item.q}</div>
      </div>
    `;
  }).join("");
}

// 質問文から4つの既存チャンネル棚へ自動仕分け（「おまかせ」選択時用）
function classifyGenre(text) {
  if (/円|値段|税|お金|給料|割引|株|保険|宝くじ|ポイント|年金|老後|投資|確率/.test(text)) return "money";
  if (/歴史|昔|国境|県境|地図|戦争|明治|江戸|法律|信号|世界|国|都市|街/.test(text)) return "history";
  if (/猫|ねこ|犬|いぬ|動物|生き物|鳥|魚|ペット|眠|体|脳/.test(text)) return "animal";
  return "tech";
}

const askForm = document.getElementById("ask-form");
if (askForm) {
  askForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    const fd = new FormData(askForm);
    if (fd.get("website")) return; // スパム用ハニーポット
    const rawQ = String(fd.get("question") || "").trim();
    const rawWhy = String(fd.get("why") || "").trim();
    let ch = String(fd.get("channel") || "auto");
    if (!rawQ) {
      document.getElementById("ask-question")?.focus();
      return;
    }
    if (ch === "auto") ch = classifyGenre(rawQ);

    const record = {
      channel: ch,
      q: rawQ,
      why: rawWhy,
      date: todayStamp(),
      at: new Date().toISOString()
    };

    // ローカル控えに保存
    try {
      const prev = JSON.parse(localStorage.getItem(STORAGE_KEY) || "[]");
      prev.unshift(record);
      localStorage.setItem(STORAGE_KEY, JSON.stringify(prev.slice(0, 100)));
    } catch {}

    // Webhook URL が設定されていれば外部（Googleスプレッドシート / Discord Worker）へ送信
    if (SITE_CONFIG.formWebhookUrl) {
      try {
        await fetch(SITE_CONFIG.formWebhookUrl, {
          method: "POST",
          mode: "no-cors",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(record)
        });
      } catch {}
    }

    const chMeta = getChannelMeta(ch);
    const stampBox = document.getElementById("stamp-box");
    const stampMsg = document.getElementById("stamp-msg");
    if (stampBox && stampMsg) {
      if (SITE_CONFIG.formWebhookUrl) {
        stampMsg.innerHTML = `<b>投函を受け付けました（自動集計シートへ送信済み）。</b><br>仕分け先の棚：<b>「${chMeta.channelTitle}」</b>（${chMeta.name}）<br>次の動画づくりの大切な手がかりにします。`;
      } else {
        const ghTitle = encodeURIComponent(`【${chMeta.name}】${rawQ.slice(0, 60)}`);
        const ghBody = encodeURIComponent(`### 動画にしてほしい「なぜ？」\n${rawQ}\n\n### きっかけ\n${rawWhy || "（記入なし）"}\n\n### 自動仕分けチャンネル\n${chMeta.channelTitle}`);
        const ghUrl = `https://github.com/YOUR_ACCOUNT/YOUR_REPO/issues/new?title=${ghTitle}&body=${ghBody}`;
        const mailSub = encodeURIComponent(`【なぜの標本室 投函】${chMeta.channelTitle}`);
        const mailHref = `mailto:${SITE_CONFIG.contactEmailUser}@${SITE_CONFIG.contactEmailDomain}?subject=${mailSub}&body=${ghBody}`;
        stampMsg.innerHTML = `<b>控えを記録し、棚を自動仕分けしました。</b><br>仕分け先：<b>「${chMeta.channelTitle}」</b>（${chMeta.name}）<br><span style="display:inline-flex;gap:8px;flex-wrap:wrap;margin-top:8px;"><a class="strip navy" style="font-size:12.5px;padding:6px 12px;" href="${mailHref}"><span>メールで運営へ届ける</span></a><a class="strip" style="font-size:12.5px;padding:6px 12px;" href="${ghUrl}" target="_blank" rel="noopener"><span>公開目安箱（GitHub）へ投稿</span></a></span>`;
      }
      stampBox.classList.add("show");
    }
    askForm.reset();
    renderInboxPreview();
  });
}

// 7. お仕事依頼メール起動＆コピー
const mailAddr = `${SITE_CONFIG.contactEmailUser}@${SITE_CONFIG.contactEmailDomain}`;
const addrEl = document.getElementById("work-mail-text");
if (addrEl) addrEl.textContent = mailAddr;

document.getElementById("work-mail-link")?.addEventListener("click", (e) => {
  e.preventDefault();
  const subject = encodeURIComponent("【なぜの標本室】制作・タイアップのご相談");
  const body = encodeURIComponent(
    "貴社名・お名前：\nご希望のチャンネル棚（総合／お金／歴史／モノ／体）：\nご相談内容：\nご希望の時期・ご予算の目安：\n"
  );
  location.href = `mailto:${mailAddr}?subject=${subject}&body=${body}`;
});

document.getElementById("work-mail-copy")?.addEventListener("click", async () => {
  const st = document.getElementById("work-copy-status");
  try {
    await navigator.clipboard.writeText(mailAddr);
    if (st) st.textContent = "アドレスをコピーしました。";
  } catch {
    if (st) st.textContent = mailAddr;
  }
});

// 8. スクロール距離を測る巻尺ギミック
const measureEl = document.getElementById("measure");
if (measureEl) {
  const m1 = measureEl.querySelector("[data-m1]");
  const m2 = measureEl.querySelector("[data-m2]");
  const updateMeasure = () => {
    const px = measureEl.getBoundingClientRect().top + window.scrollY;
    const meters = Math.max(0.05, (px * 0.25) / 1000);
    const distLabel = meters < 1 ? `約 ${Math.round(meters * 100)} cm` : `約 ${meters.toFixed(1)} m`;
    const screens = Math.max(1, Math.round(px / Math.max(window.innerHeight, 400)));
    const soundMs = ((meters / 340) * 1000).toFixed(2);
    const walkSec = (meters / 1.3).toFixed(2);
    if (m1) m1.innerHTML = `このページの上からここまで、<span class="nb">${distLabel}</span> 送りました（画面 ${screens} 枚分）。`;
    if (m2) m2.textContent = `音が進むなら ${soundMs} ミリ秒。人が歩く速さなら ${walkSec} 秒の道のりです。`;
  };
  updateMeasure();
  window.addEventListener("resize", updateMeasure);
  window.addEventListener("scroll", updateMeasure, { passive: true });
}

// 初期描画実行
renderChannels();
renderPickup();
renderShelf();
renderPromptChips();
renderInboxPreview();
