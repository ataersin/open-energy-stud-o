// Baraj çevresinin basit 3B görünümü. Dış kütüphane kullanmaz, WebGL2 ister.
import { h } from "./grafik.js";

const GOLGE = `#version 300 es
in vec3 yer; in vec4 renk; uniform mat4 m; uniform float abarti; out vec4 r; out vec3 p;
void main() { p = vec3(yer.x, yer.y * abarti, yer.z); gl_Position = m * vec4(p, 1.0); r = renk; }`;
const BOYA = `#version 300 es
precision highp float; in vec4 r; in vec3 p; out vec4 c; uniform vec3 goz; uniform float su, uzak, olcek;
void main() {
  vec3 b = goz - p; float d = length(b); b /= d; vec3 pus = vec3(0.86, 0.92, 0.95), k = r.rgb;
  if (su > 0.5) {  // dalgacık, gök yansıması ve güneş parıltısı
    vec2 q = p.xz / olcek; float a = clamp(1.0 - d / uzak * 1.6, 0.0, 1.0) * 0.06;
    vec3 n = normalize(vec3(a * (sin(q.x * 3.1 + q.y * 1.7) + sin(q.x * 7.3 - q.y * 5.1)), 1.0, a * (sin(q.y * 3.7 - q.x * 1.3) + sin(q.y * 6.1 + q.x * 4.7))));
    float f = 0.06 + 0.7 * pow(1.0 - max(dot(b, n), 0.0), 4.0), g = pow(max(dot(n, normalize(b + normalize(vec3(-0.5, 0.75, -0.45)))), 0.0), 160.0);
    k = mix(k, vec3(0.72, 0.85, 0.92), f) + g * 0.6;
  }
  c = vec4(mix(k, pus, smoothstep(0.35, 1.0, d / uzak) * 0.85), r.a);
}`;

const carp = (a, b) => { const c = new Float32Array(16); for (let i = 0; i < 4; i++) for (let j = 0; j < 4; j++) for (let k = 0; k < 4; k++) c[4 * i + j] += a[4 * k + j] * b[4 * i + k]; return c; };
function bakis(goz, hedef) {
  const n = (v) => { const u = Math.hypot(...v); return v.map((x) => x / u); }, x3 = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]], nokta = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
  const z = n(goz.map((g, i) => g - hedef[i])), x = n(x3([0, 1, 0], z)), y = x3(z, x);
  return [x[0], y[0], z[0], 0, x[1], y[1], z[1], 0, x[2], y[2], z[2], 0, -nokta(x, goz), -nokta(y, goz), -nokta(z, goz), 1];
}

// v: {ag, gol, baraj:[x,y], dere, seviye, santral:[x,y,kot]|null, hucre (m), aci}
export function ucBoyut(kutu, v) {
  const tuval = h("canvas", { "aria-label": "Barajın 3B görünümü", role: "img" }), gl = tuval.getContext("webgl2", { antialias: true, premultipliedAlpha: false });
  if (!gl) throw new Error("Bu bilgisayarın ekran kartı 3B görünümü açamıyor. Harita görünümü çalışmaya devam eder.");
  const { ag, gol, hucre } = v, [bx, by] = v.baraj;
  // Gölün ve barajın çevresi; en çok 320 x 320 nokta
  let sol = bx, sag = bx, ust = by, alt = by;
  for (let i = 0; i < gol.maske.length; i++) if (gol.maske[i]) { const x = i % ag.en, y = (i - x) / ag.en; if (x < sol) sol = x; if (x > sag) sag = x; if (y < ust) ust = y; if (y > alt) alt = y; }
  if (v.santral) { sol = Math.min(sol, v.santral[0]); sag = Math.max(sag, v.santral[0]); ust = Math.min(ust, v.santral[1]); alt = Math.max(alt, v.santral[1]); }
  const pay = Math.max(60, Math.round(0.25 * Math.max(sag - sol, alt - ust)));
  sol = Math.max(0, sol - pay); sag = Math.min(ag.en - 1, sag + pay); ust = Math.max(0, ust - pay); alt = Math.min(ag.boy - 1, alt + pay);
  const adim = Math.max(1, Math.ceil(Math.max(sag - sol, alt - ust) / 320)), nx = Math.floor((sag - sol) / adim) + 1, ny = Math.floor((alt - ust) / adim) + 1, ox = (sol + sag) / 2, oy = (ust + alt) / 2, taban = v.dere;
  const X = (x) => (x - ox) * hucre, Z = (y) => (y - oy) * hucre, genislik = Math.max(sag - sol, alt - ust) * hucre;
  const z = new Float32Array(nx * ny);
  for (let j = 0; j < ny; j++) for (let i = 0; i < nx; i++) z[j * nx + i] = ag.z[(ust + j * adim) * ag.en + sol + i * adim];
  const kiyida = (x, y) => { for (let b = -3; b <= 3; b++) for (let a = -3; a <= 3; a++) { const X2 = x + a * adim, Y2 = y + b * adim; if (X2 >= 0 && Y2 >= 0 && X2 < ag.en && Y2 < ag.boy && gol.maske[Y2 * ag.en + X2]) return true; } return false; };
  // Yüzey rengi: düz yer çayır, orta eğim orman, dik yamaç kaya, yüksek yer çıplak ve karlı; göl kıyısı açık toprak
  const boya = new Uint8Array(4 * nx * ny), karis = (a, b, t) => a.map((x, i) => x + (b[i] - x) * Math.min(1, Math.max(0, t))), birimBoy = 2 * adim * hucre;
  for (let j = 0; j < ny; j++) for (let i = 0; i < nx; i++) {
    const k = j * nx + i, v0 = z[k], gx = (z[k + (i < nx - 1 ? 1 : 0)] - z[k - (i ? 1 : 0)]) / birimBoy, gy = (z[k + (j < ny - 1 ? nx : 0)] - z[k - (j ? nx : 0)]) / birimBoy, egim = Math.hypot(gx, gy), gurultu = Math.abs(Math.sin(i * 12.9898 + j * 78.233) * 43758.5453) % 1;
    let c = karis([150, 172, 104], [74, 108, 66], (egim - 0.06) * 5 + 0.35 * gurultu); c = karis(c, [150, 138, 120], (egim - 0.55) * 3); c = karis(c, [176, 166, 140], (v0 - 1900) / 500); c = karis(c, [246, 248, 250], (v0 - 2700) / 300 - egim * 0.4);
    if (Math.abs(v0 - v.seviye) < 5 && kiyida(sol + i * adim, ust + j * adim)) c = karis(c, [205, 190, 150], 0.7);
    const isik = Math.min(1.25, Math.max(0.35, 0.35 + 0.95 * (0.75 + 1.5 * (0.5 * gx + 0.45 * gy)) / Math.sqrt(1 + 2.25 * (gx * gx + gy * gy)))) * (0.95 + 0.1 * gurultu);
    for (let q = 0; q < 3; q++) boya[4 * k + q] = Math.min(255, c[q] * isik); boya[4 * k + 3] = 255;
  }

  const parcalar = [];
  const ekle = (yer, renk, sira, saydam = false) => {
    const vao = gl.createVertexArray(); gl.bindVertexArray(vao);
    for (const [k, veri, boy, tur, normal] of [[0, new Float32Array(yer), 3, gl.FLOAT, false], [1, new Uint8Array(renk), 4, gl.UNSIGNED_BYTE, true]]) { gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer()); gl.bufferData(gl.ARRAY_BUFFER, veri, gl.STATIC_DRAW); gl.enableVertexAttribArray(k); gl.vertexAttribPointer(k, boy, tur, normal, 0, 0); }
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, gl.createBuffer()); gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, new Uint32Array(sira), gl.STATIC_DRAW);
    parcalar.push({ vao, adet: sira.length, saydam });
  };
  // Arazi
  const yer = new Float32Array(3 * nx * ny), sira = [];
  for (let j = 0; j < ny; j++) for (let i = 0; i < nx; i++) {
    const k = j * nx + i; yer.set([X(sol + i * adim), z[k] - taban, Z(ust + j * adim)], 3 * k);
    if (i < nx - 1 && j < ny - 1) sira.push(k, k + nx, k + 1, k + 1, k + nx, k + nx + 1);
  }
  ekle(yer, boya, sira);
  // Kutu: köşeler ve yüz renkleri; alt ve üst dörtgen verilir
  const kati = (altD, ustD, renk) => {
    const p = [], r = [], s = [], yuz = (a, b, c, d, isik) => { const n = p.length / 3; for (const q of [a, b, c, d]) { p.push(...q); r.push(...renk.map((x) => x * isik), 255); } s.push(n, n + 1, n + 2, n, n + 2, n + 3); };
    yuz(...ustD, 1); for (let k = 0; k < 4; k++) yuz(altD[k], altD[(k + 1) % 4], ustD[(k + 1) % 4], ustD[k], [0.86, 0.7, 0.62, 0.78][k]);
    ekle(p, r, s);
  };
  // Baraj gövdesi: tepesi suyun biraz üstünde, tabana doğru kalınlaşır
  if (gol.eksen) {
    const [a, b] = [gol.eksen.a, gol.eksen.b].map(([x, y]) => [X(x), Z(y)]), dx = b[0] - a[0], dz = b[1] - a[1], u = Math.hypot(dx, dz) || 1, n = [-dz / u, dx / u], boy = v.seviye - v.dere, tepe = boy + Math.max(3, boy * 0.05), t1 = Math.max(6, hucre * 0.45), t2 = t1 + 0.35 * boy, uz = hucre * 0.6;
    const A = [a[0] - dx / u * uz, a[1] - dz / u * uz], B = [b[0] + dx / u * uz, b[1] + dz / u * uz], kose = (t, y) => [[A[0] + n[0] * t, y, A[1] + n[1] * t], [B[0] + n[0] * t, y, B[1] + n[1] * t], [B[0] - n[0] * t, y, B[1] - n[1] * t], [A[0] - n[0] * t, y, A[1] - n[1] * t]];
    kati(kose(t2, -10), kose(t1, tepe), v.dolgu ? [186, 162, 118] : [220, 222, 219]);
    kati(kose(t1 * 0.55, tepe), kose(t1 * 0.55, tepe + Math.max(0.6, boy * 0.008)), [92, 98, 102]);  // tepe yolu
    if (!v.dolgu) for (const f of [0.38, 0.44, 0.5, 0.56, 0.62]) {  // dolusavak ayakları
      const cx = A[0] + (B[0] - A[0]) * f, cz = A[1] + (B[1] - A[1]) * f, g2 = Math.max(1.5, u * 0.008), dik = (t, y) => [[cx - dx / u * g2 + n[0] * t, y, cz - dz / u * g2 + n[1] * t], [cx + dx / u * g2 + n[0] * t, y, cz + dz / u * g2 + n[1] * t], [cx + dx / u * g2 - n[0] * t, y, cz + dz / u * g2 - n[1] * t], [cx - dx / u * g2 - n[0] * t, y, cz - dz / u * g2 - n[1] * t]];
      kati(dik(t1 * 1.15, tepe - boy * 0.12), dik(t1 * 1.15, tepe + boy * 0.07), [170, 177, 178]);
    }
  }
  // Santral binası ve boru
  if (v.santral) {
    const [sx, sy, kot] = v.santral, x = X(sx), y = Z(sy), g = Math.max(15, genislik / 130), k = kot - taban, dort = (r, h2) => [[x - r, h2, y - r], [x + r, h2, y - r], [x + r, h2, y + r], [x - r, h2, y + r]];
    kati(dort(g, k - 5), dort(g, k + g * 1.1), [240, 241, 238]); kati(dort(g * 1.12, k + g * 1.1), dort(g * 0.5, k + g * 1.6), [11, 74, 94]);
    const n = 60, bo = [], br = [], bs = [], w = Math.max(4, genislik / 500), ux = x - X(bx), uz = y - Z(by), l = Math.hypot(ux, uz) || 1, px = -uz / l * w, pz = ux / l * w;
    for (let i = 0; i <= n; i++) {  // boru arazinin biraz üstünden gider
      const f = i / n, cx = Math.round(bx + (sx - bx) * f), cy = Math.round(by + (sy - by) * f), h2 = ag.z[cy * ag.en + cx] - taban + w * 1.5, qx = X(bx) + ux * f, qz = Z(by) + uz * f;
      bo.push(qx + px, h2, qz + pz, qx - px, h2, qz - pz); br.push(240, 180, 41, 255, 240, 180, 41, 255);
      if (i) { const m = 2 * i; bs.push(m - 2, m - 1, m, m, m - 1, m + 1); }
    }
    ekle(bo, br, bs);
  }
  // Su yüzeyi: kıyıda bir hücre taşırılır, arazi örter
  const islak = (i, j) => { for (let b = -1; b <= 1; b++) for (let a = -1; a <= 1; a++) { const x = sol + (i + a) * adim, y = ust + (j + b) * adim; if (x >= 0 && y >= 0 && x < ag.en && y < ag.boy && gol.maske[y * ag.en + x]) return true; } return false; };
  let golX = 0, golY = 0, golN = 0;
  for (let k = 0; k < gol.maske.length; k += 5) if (gol.maske[k]) { golX += k % ag.en; golY += Math.floor(k / ag.en); golN++; }
  // Su, baraj ekseninin göl tarafında kalır
  const taraf = (x, y) => { const { a, b } = gol.eksen; return (b[0] - a[0]) * (y - a[1]) - (b[1] - a[1]) * (x - a[0]); }, golTarafi = gol.eksen && golN ? Math.sign(taraf(golX / golN, golY / golN)) : 0;
  const sy = [], sr = [], ss = [], su = v.seviye - taban;
  for (let j = 0; j < ny - 1; j++) for (let i = 0; i < nx - 1; i++) if (islak(i, j) && islak(i + 1, j + 1) && (!golTarafi || taraf(sol + (i + 0.5) * adim, ust + (j + 0.5) * adim) * golTarafi >= 0)) {
    const n = sy.length / 3, x = X(sol + i * adim), q = Z(ust + j * adim), d = adim * hucre;
    sy.push(x, su, q, x + d, su, q, x + d, su, q + d, x, su, q + d); for (let k = 0; k < 4; k++) sr.push(20, 92, 128, 235); ss.push(n, n + 1, n + 2, n, n + 2, n + 3);
  }
  ekle(sy, sr, ss, true);

  const program = gl.createProgram();
  for (const [tur, kaynak] of [[gl.VERTEX_SHADER, GOLGE], [gl.FRAGMENT_SHADER, BOYA]]) { const s = gl.createShader(tur); gl.shaderSource(s, kaynak); gl.compileShader(s); gl.attachShader(program, s); }
  gl.bindAttribLocation(program, 0, "yer"); gl.bindAttribLocation(program, 1, "renk"); gl.linkProgram(program); gl.useProgram(program);
  const uM = gl.getUniformLocation(program, "m"), uA = gl.getUniformLocation(program, "abarti"), uG = gl.getUniformLocation(program, "goz"), uS = gl.getUniformLocation(program, "su"), uU = gl.getUniformLocation(program, "uzak"), uO = gl.getUniformLocation(program, "olcek");
  // İlk bakış: akış aşağısından baraja doğru
  let g = [0, 0], agir = 0;
  for (let i = 0; i < gol.maske.length; i += 7) if (gol.maske[i]) { g[0] += i % ag.en - bx; g[1] += Math.floor(i / ag.en) - by; agir++; }
  const aci = v.aci ?? { yon: agir ? Math.atan2(-g[0], -g[1]) : 0.6, egim: 0.55, uzak: Math.max(genislik * 0.55, 6 * (v.seviye - v.dere)), hedef: [X(bx), (v.seviye - v.dere) * 0.7, Z(by)], abarti: 1.5 };
  let bekliyor = false, acik = true;
  const ciz = () => {
    bekliyor = false; if (!acik || !tuval.clientWidth) return;
    const o = Math.min(2, devicePixelRatio || 1), w = tuval.width = tuval.clientWidth * o, b = tuval.height = tuval.clientHeight * o, f = 1 / Math.tan(0.4), yak = aci.uzak / 60, uzak = aci.uzak + 3 * genislik;
    const hedef = [aci.hedef[0], aci.hedef[1] * aci.abarti, aci.hedef[2]], goz = [hedef[0] + aci.uzak * Math.cos(aci.egim) * Math.sin(aci.yon), hedef[1] + aci.uzak * Math.sin(aci.egim), hedef[2] + aci.uzak * Math.cos(aci.egim) * Math.cos(aci.yon)];
    const izdusum = [f * b / w, 0, 0, 0, 0, f, 0, 0, 0, 0, (uzak + yak) / (yak - uzak), -1, 0, 0, 2 * uzak * yak / (yak - uzak), 0];
    gl.viewport(0, 0, w, b); gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT); gl.enable(gl.DEPTH_TEST);
    gl.uniformMatrix4fv(uM, false, carp(izdusum, bakis(goz, hedef))); gl.uniform1f(uA, aci.abarti); gl.uniform3f(uG, ...goz); gl.uniform1f(uU, aci.uzak + 1.6 * genislik); gl.uniform1f(uO, Math.max(6, aci.uzak / 90));
    for (const p of parcalar) { gl.uniform1f(uS, p.saydam ? 1 : 0); if (p.saydam) { gl.enable(gl.BLEND); gl.blendFuncSeparate(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA, gl.ONE, gl.ONE); } gl.bindVertexArray(p.vao); gl.drawElements(gl.TRIANGLES, p.adet, gl.UNSIGNED_INT, 0); gl.disable(gl.BLEND); }
  };
  const iste = () => { if (!bekliyor) { bekliyor = true; requestAnimationFrame(ciz); } };
  let bas = null;
  tuval.addEventListener("pointerdown", (o) => { bas = [o.clientX, o.clientY]; tuval.setPointerCapture(o.pointerId); });
  tuval.addEventListener("pointerup", () => { bas = null; });
  tuval.addEventListener("pointercancel", () => { bas = null; });
  tuval.addEventListener("contextmenu", (o) => o.preventDefault());
  tuval.addEventListener("pointermove", (o) => {
    if (!bas) return;
    const dx = o.clientX - bas[0], dy = o.clientY - bas[1]; bas = [o.clientX, o.clientY];
    if (o.shiftKey || o.buttons === 2) { const k = aci.uzak / 700, c = Math.cos(aci.yon), s = Math.sin(aci.yon); aci.hedef[0] -= (dx * c + dy * s) * k; aci.hedef[2] -= (-dx * s + dy * c) * k; }
    else { aci.yon -= dx * 0.006; aci.egim = Math.min(1.5, Math.max(0.05, aci.egim + dy * 0.005)); }
    iste();
  });
  tuval.addEventListener("wheel", (o) => { o.preventDefault(); aci.uzak = Math.min(3 * genislik, Math.max(genislik / 40, aci.uzak * (o.deltaY > 0 ? 1.12 : 0.89))); iste(); }, { passive: false });
  const surgu = h("input", { type: "range", min: 1, max: 3, step: 0.1, value: aci.abarti, "aria-label": "Yükseklik abartısı", oninput: () => { aci.abarti = +surgu.value; iste(); } });
  kutu.append(tuval, h("div", { class: "uc-alt" }, h("span", {}, "Sürükle: döndür. Shift veya sağ tuş: kaydır. Tekerlek: yakınlaş."), h("label", {}, "Yükseklik abartısı ", surgu)));
  const izle = new ResizeObserver(iste); izle.observe(kutu); iste();
  return { aci, kapat: () => { acik = false; izle.disconnect(); gl.getExtension("WEBGL_lose_context")?.loseContext(); } };
}
