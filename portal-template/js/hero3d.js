// 生 WebGL + Canvas 2D 図版テクスチャ（「板」）による3D標本机ヒーローステージ
// ?at=<秒> パラメータで任意の時刻の静止フレーム描画にも対応

function createSpecimenCardTexture(kind) {
  const c = document.createElement("canvas");
  c.width = 512;
  c.height = 340;
  const g = c.getContext("2d");

  // 和紙ベース
  g.fillStyle = "#f9f1df";
  g.fillRect(0, 0, 512, 340);

  // 紙の繊維ノイズ
  for (let i = 0; i < 1400; i++) {
    const x = (Math.sin(i * 91.7) * 0.5 + 0.5) * 512;
    const y = (Math.cos(i * 57.3) * 0.5 + 0.5) * 340;
    g.fillStyle = i % 2 === 0 ? "rgba(95,68,35,0.045)" : "rgba(255,255,255,0.22)";
    g.fillRect(x, y, 2, 2);
  }

  // 方眼罫線
  g.strokeStyle = "rgba(110, 80, 42, 0.13)";
  g.lineWidth = 1;
  for (let x = 24; x < 512; x += 24) {
    g.beginPath(); g.moveTo(x, 16); g.lineTo(x, 324); g.stroke();
  }
  for (let y = 24; y < 340; y += 24) {
    g.beginPath(); g.moveTo(16, y); g.lineTo(496, y); g.stroke();
  }

  const meta = [
    { badge: "数字でわかる老後とお金", color: "#1f513b", title: "¥980 vs ¥1,000", sub: "左端の数字と脳の錯覚" },
    { badge: "世界の分かれ道",         color: "#a83825", title: "緑色と「青信号」", sub: "昭和5年の新聞と言葉の境" },
    { badge: "AIのなぜ研究所",         color: "#7a4f1b", title: "8・16・32GBの秘密", sub: "2進数スイッチの設計図" },
    { badge: "ねこいぬ・どうぶつ日和", color: "#342c63", title: "猫と狭い箱の実験", sub: "壁に囲まれる安心の本能" }
  ][kind % 4];

  // 外枠
  g.strokeStyle = meta.color;
  g.lineWidth = 3;
  g.strokeRect(14, 14, 484, 312);

  // 左上ラベル帯
  g.fillStyle = meta.color;
  g.fillRect(26, 26, 168, 30);
  g.fillStyle = "#f8efd9";
  g.font = "700 14px 'Hiragino Sans', sans-serif";
  g.fillText(meta.badge, 38, 46);

  // 図版イラスト描画
  g.save();
  g.translate(370, 175);
  g.strokeStyle = meta.color;
  g.fillStyle = meta.color;
  g.lineWidth = 3;
  if (kind % 4 === 0) {
    // 値札と棒グラフ
    g.strokeRect(-72, -55, 140, 74);
    g.beginPath(); g.arc(-54, -18, 6, 0, Math.PI * 2); g.stroke();
    g.font = "800 30px Georgia, serif";
    g.fillText("¥980", -36, -8);
    g.fillStyle = "rgba(31,81,59,0.22)";
    g.fillRect(-62, 36, 36, 36);
    g.fillStyle = meta.color;
    g.fillRect(-10, 24, 36, 48);
  } else if (kind % 4 === 1) {
    // コンパスと3灯信号
    g.beginPath(); g.arc(0, 0, 62, 0, Math.PI * 2); g.stroke();
    g.beginPath(); g.moveTo(0, -52); g.lineTo(14, 0); g.lineTo(0, 52); g.lineTo(-14, 0); g.closePath(); g.stroke();
    g.fillStyle = "#2b8a6e";
    g.beginPath(); g.arc(0, 0, 15, 0, Math.PI * 2); g.fill();
  } else if (kind % 4 === 2) {
    // 丸穴と定幅円・六角形
    g.beginPath(); g.arc(0, 0, 58, 0, Math.PI * 2); g.stroke();
    g.beginPath();
    for (let k = 0; k < 6; k++) {
      const a = (k * Math.PI) / 3;
      const px = Math.cos(a) * 38, py = Math.sin(a) * 38;
      k === 0 ? g.moveTo(px, py) : g.lineTo(px, py);
    }
    g.closePath();
    g.stroke();
  } else {
    // 波形スペクトル
    g.beginPath();
    for (let x = -75; x <= 75; x += 3) {
      const y = Math.sin(x * 0.14) * 28 * Math.cos(x * 0.035);
      x === -75 ? g.moveTo(x, y) : g.lineTo(x, y);
    }
    g.stroke();
  }
  g.restore();

  // 題字
  g.fillStyle = "#221911";
  g.font = "800 28px 'Hiragino Mincho ProN', 'Yu Mincho', serif";
  g.fillText(meta.title, 30, 145);
  g.fillStyle = "#5c4b3a";
  g.font = "600 17px 'Hiragino Sans', sans-serif";
  g.fillText(meta.sub, 30, 182);

  // 下部標本番号
  g.fillStyle = "rgba(60, 42, 22, 0.55)";
  g.font = "700 13px monospace";
  g.fillText(`SPECIMEN #0${kind + 1} // NAZE ARCHIVE`, 30, 302);

  return c;
}

export function mountHero3D(container) {
  if (!container) return;
  const params = new URLSearchParams(location.search);
  const fixedAt = params.has("at") ? parseFloat(params.get("at")) : null;
  const reduceMotion = matchMedia("(prefers-reduced-motion: reduce)").matches;

  const canvas = document.createElement("canvas");
  container.innerHTML = "";
  container.appendChild(canvas);

  const gl = canvas.getContext("webgl", { antialias: true, alpha: false });
  if (!gl) return;

  // 机シェーダー（木目＋窓枠の斜めスポット光＋ビネット）
  const deskVS = `
    attribute vec2 aPos;
    varying vec2 vUv;
    void main() {
      vUv = aPos * 0.5 + 0.5;
      gl_Position = vec4(aPos, 0.0, 1.0);
    }
  `;
  const deskFS = `
    precision highp float;
    varying vec2 vUv;
    uniform vec2 uRes;
    uniform float uTime;

    float hash(vec2 p) {
      return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453123);
    }
    float noise(vec2 p) {
      vec2 i = floor(p), f = fract(p);
      vec2 u = f * f * (3.0 - 2.0 * f);
      return mix(mix(hash(i), hash(i + vec2(1.0, 0.0)), u.x),
                 mix(hash(i + vec2(0.0, 1.0)), hash(i + vec2(1.0, 1.0)), u.x), u.y);
    }

    void main() {
      vec2 aspect = vec2(uRes.x / max(uRes.y, 1.0), 1.0);
      vec2 p = (vUv - 0.5) * aspect;

      // 温かい木目机ベース
      float grain = noise(vec2(p.x * 5.0, p.y * 42.0 + noise(p * 6.0) * 2.2));
      vec3 woodDark = vec3(0.18, 0.12, 0.07);
      vec3 woodWarm = vec3(0.38, 0.25, 0.14);
      vec3 col = mix(woodDark, woodWarm, 0.42 + 0.45 * grain);

      // 机の上の方眼カッターマット風ガイド
      vec2 g1 = abs(fract(p * 11.0) - 0.5);
      float lineMinor = 1.0 - smoothstep(0.0, 0.025, min(g1.x, g1.y));
      col = mix(col, vec3(0.55, 0.43, 0.27), lineMinor * 0.14);

      // 窓枠から斜めに差し込む太陽光（ゴボ影）
      float rotX = p.x * 0.82 + p.y * 0.57;
      float rotY = -p.x * 0.57 + p.y * 0.82;
      float winMaskX = smoothstep(-0.62, -0.45, rotX) * (1.0 - smoothstep(0.52, 0.72, rotX));
      float winMaskY = smoothstep(-0.48, -0.32, rotY) * (1.0 - smoothstep(0.45, 0.62, rotY));
      float mullionX = smoothstep(0.02, 0.055, abs(rotX - 0.04));
      float mullionY = smoothstep(0.02, 0.055, abs(rotY - 0.06));
      float sunbeam = winMaskX * winMaskY * (0.35 + 0.65 * mullionX * mullionY);

      // 空気中の微細な塵のきらめき
      float dust = pow(noise(p * 26.0 + vec2(uTime * 0.08, -uTime * 0.05)), 7.0);
      col += vec3(0.44, 0.31, 0.15) * sunbeam;
      col += vec3(0.95, 0.82, 0.55) * dust * sunbeam * 0.55;

      // 周辺減光
      float vig = 1.0 - 0.46 * dot(vUv - 0.5, vUv - 0.5) * 1.8;
      col *= clamp(vig, 0.35, 1.0);

      gl_FragColor = vec4(pow(clamp(col, 0.0, 1.0), vec3(0.92)), 1.0);
    }
  `;

  // 3D 標本カードシェーダー（透視投影＋斜めライティング＋落ち影パス対応）
  const cardVS = `
    attribute vec2 aQuad;
    uniform vec2 uAspect;
    uniform vec3 uCenter;
    uniform vec2 uSize;
    uniform float uTiltX;
    uniform float uTiltY;
    uniform float uRotZ;
    uniform float uIsShadow;
    varying vec2 vUv;
    varying float vLight;

    void main() {
      vUv = vec2(aQuad.x * 0.5 + 0.5, 0.5 - aQuad.y * 0.5);
      vec3 local = vec3(aQuad.x * uSize.x, aQuad.y * uSize.y, 0.0);

      // Z回転
      float cz = cos(uRotZ), sz = sin(uRotZ);
      local.xy = mat2(cz, -sz, sz, cz) * local.xy;
      // X・Yの3D傾き
      float cy = cos(uTiltY), sy = sin(uTiltY);
      local.xz = mat2(cy, -sy, sy, cy) * local.xz;
      float cx = cos(uTiltX), sx = sin(uTiltX);
      local.yz = mat2(cx, -sx, sx, cx) * local.yz;

      vec3 world = uCenter + local;
      if (uIsShadow > 0.5) {
        // 光源方向に応じた机面(z=0)への影投影
        float h = max(world.z, 0.02);
        world.x += h * 0.42;
        world.y -= h * 0.36;
        world.z = 0.0;
      }

      // 簡易透視投影カメラ（斜め上からの俯瞰）
      float camDist = 2.6 - world.z;
      vec2 proj = world.xy / max(camDist, 0.4) * 2.1;
      proj.x /= uAspect.x;

      // 法線による紙面の陰影
      vec3 n = normalize(vec3(-sin(uTiltY), sin(uTiltX), cos(uTiltY) * cos(uTiltX)));
      vec3 lDir = normalize(vec3(-0.45, 0.4, 0.8));
      vLight = 0.72 + 0.36 * max(dot(n, lDir), 0.0);

      gl_Position = vec4(proj, 0.0, 1.0);
    }
  `;
  const cardFS = `
    precision highp float;
    varying vec2 vUv;
    varying float vLight;
    uniform sampler2D uTex;
    uniform float uIsShadow;
    uniform float uAlpha;

    void main() {
      if (uIsShadow > 0.5) {
        // 端をぼかしたソフトシャドウ
        vec2 d = abs(vUv - 0.5) * 2.0;
        float edge = (1.0 - smoothstep(0.76, 1.0, d.x)) * (1.0 - smoothstep(0.76, 1.0, d.y));
        gl_FragColor = vec4(0.04, 0.02, 0.01, 0.36 * edge * uAlpha);
        return;
      }
      vec4 tex = texture2D(uTex, vUv);
      vec3 lit = tex.rgb * vLight;
      gl_FragColor = vec4(lit, tex.a * uAlpha);
    }
  `;

  function compile(type, src) {
    const s = gl.createShader(type);
    gl.shaderSource(s, src);
    gl.compileShader(s);
    return s;
  }
  function link(vs, fs) {
    const p = gl.createProgram();
    gl.attachShader(p, compile(gl.VERTEX_SHADER, vs));
    gl.attachShader(p, compile(gl.FRAGMENT_SHADER, fs));
    gl.linkProgram(p);
    return p;
  }

  const deskProg = link(deskVS, deskFS);
  const cardProg = link(cardVS, cardFS);

  const quadBuf = gl.createBuffer();
  gl.bindBuffer(gl.ARRAY_BUFFER, quadBuf);
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]), gl.STATIC_DRAW);

  // 4ジャンルのCanvas図版をWebGLテクスチャとして焼き込み
  const textures = [0, 1, 2, 3].map((k) => {
    const texCanvas = createSpecimenCardTexture(k);
    const tex = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, tex);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, texCanvas);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    return tex;
  });

  const cards = [
    { tex: 0, baseX: 0.42, baseY: 0.24, z: 0.22, rot: -0.14, phase: 0.0 },
    { tex: 1, baseX: 0.88, baseY: -0.14, z: 0.34, rot: 0.11, phase: 1.6 },
    { tex: 2, baseX: 0.26, baseY: -0.34, z: 0.16, rot: 0.07, phase: 3.1 },
    { tex: 3, baseX: 0.78, baseY: 0.35, z: 0.28, rot: -0.09, phase: 4.7 },
    { tex: 0, baseX: -0.68, baseY: -0.32, z: 0.15, rot: 0.16, phase: 2.3 }
  ];

  function resize() {
    const dpr = Math.min(2, window.devicePixelRatio || 1);
    const w = Math.max(320, container.clientWidth);
    const h = Math.max(320, container.clientHeight);
    if (canvas.width !== Math.round(w * dpr) || canvas.height !== Math.round(h * dpr)) {
      canvas.width = Math.round(w * dpr);
      canvas.height = Math.round(h * dpr);
    }
  }

  function renderFrame(t) {
    resize();
    const W = canvas.width;
    const H = canvas.height;
    gl.viewport(0, 0, W, H);

    // 1. 机と窓の太陽光の描画
    gl.disable(gl.BLEND);
    gl.useProgram(deskProg);
    gl.bindBuffer(gl.ARRAY_BUFFER, quadBuf);
    const aPos = gl.getAttribLocation(deskProg, "aPos");
    gl.enableVertexAttribArray(aPos);
    gl.vertexAttribPointer(aPos, 2, gl.FLOAT, false, 0, 0);
    gl.uniform2f(gl.getUniformLocation(deskProg, "uRes"), W, H);
    gl.uniform1f(gl.getUniformLocation(deskProg, "uTime"), t);
    gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);

    // 2. 標本カードの落ち影と本体の3D描画
    gl.enable(gl.BLEND);
    gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);
    gl.useProgram(cardProg);
    const aQuad = gl.getAttribLocation(cardProg, "aQuad");
    gl.enableVertexAttribArray(aQuad);
    gl.vertexAttribPointer(aQuad, 2, gl.FLOAT, false, 0, 0);
    gl.uniform2f(gl.getUniformLocation(cardProg, "uAspect"), W / Math.max(H, 1), 1.0);
    gl.uniform2f(gl.getUniformLocation(cardProg, "uSize"), 0.34, 0.225);

    const sorted = cards
      .map((c) => {
        const driftX = Math.sin(t * 0.28 + c.phase) * 0.07;
        const driftY = Math.cos(t * 0.23 + c.phase * 1.2) * 0.055;
        const lift = c.z + Math.sin(t * 0.45 + c.phase) * 0.04;
        const tiltX = Math.sin(t * 0.35 + c.phase) * 0.11;
        const tiltY = Math.cos(t * 0.31 + c.phase) * 0.14;
        const rotZ = c.rot + Math.sin(t * 0.2 + c.phase) * 0.04;
        return { ...c, x: c.baseX + driftX, y: c.baseY + driftY, lift, tiltX, tiltY, rotZ };
      })
      .sort((a, b) => a.lift - b.lift);

    for (const isShadow of [1.0, 0.0]) {
      gl.uniform1f(gl.getUniformLocation(cardProg, "uIsShadow"), isShadow);
      for (const c of sorted) {
        gl.activeTexture(gl.TEXTURE0);
        gl.bindTexture(gl.TEXTURE_2D, textures[c.tex]);
        gl.uniform1i(gl.getUniformLocation(cardProg, "uTex"), 0);
        gl.uniform3f(gl.getUniformLocation(cardProg, "uCenter"), c.x, c.y, c.lift);
        gl.uniform1f(gl.getUniformLocation(cardProg, "uTiltX"), c.tiltX);
        gl.uniform1f(gl.getUniformLocation(cardProg, "uTiltY"), c.tiltY);
        gl.uniform1f(gl.getUniformLocation(cardProg, "uRotZ"), c.rotZ);
        gl.uniform1f(gl.getUniformLocation(cardProg, "uAlpha"), 1.0);
        gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
      }
    }
  }

  if (fixedAt !== null || reduceMotion) {
    renderFrame(fixedAt ?? 4.0);
    window.addEventListener("resize", () => renderFrame(fixedAt ?? 4.0));
    return;
  }

  const t0 = performance.now();
  let raf = 0;
  function tick(now) {
    renderFrame((now - t0) / 1000);
    raf = requestAnimationFrame(tick);
  }
  raf = requestAnimationFrame(tick);
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) cancelAnimationFrame(raf);
    else raf = requestAnimationFrame(tick);
  });
}
