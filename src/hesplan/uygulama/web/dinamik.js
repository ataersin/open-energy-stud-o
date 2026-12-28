// Santral dinamiği ve türbinin içi: canlandırma, hız üçgenleri, grafikler. Kurallar: docs/kararlar/0018-santral-dinamigi.md
import { BOYA, egri, h, RENK, s, sayi } from "./grafik.js";
import { baslik, bilgi, hesapGirdisi, kart, not, olcu, secim, sinirNotu, tesis } from "./ekranlar.js";
import { turbinKesiti } from "./teknikcizim.js";
import { birimli, birimIkili } from "./olcu.js";

let u;
export const bagla = (uygulama) => { u = uygulama; };
const T = 2 * Math.PI, ayar = () => (tesis().dinamik ??= {});
const sakin = () => matchMedia("(prefers-reduced-motion: reduce)").matches;
const TIP = { francis: "Francis", kaplan: "Kaplan", uskur: "Pervane", pelton: "Pelton", capraz: "Çapraz akışlı" };
// Farklı ünitelerde incelenen ünite; seçilmediyse en büyüğü
const uniteSecimi = () => {
  const l = u.proje().santraller[u.secili()].santral.makine?.uniteler, a = ayar();
  if (!l) { delete a.unite; return null; }
  if (!l.some((x) => x.kimlik === a.unite)) a.unite = l.reduce((x, y) => y.debi_maks_m3s > x.debi_maks_m3s ? y : x).kimlik;
  return secim("İncelenen ünite", a.unite, l.map((x) => [x.kimlik, x.kimlik]), (x) => { a.unite = x; });
};
const alan = (k, ek) => u.sayiAlani({ alt: 0, ...ek, deger: ayar()[k] ?? ek.varsayilan ?? null, yaz: (x) => { if (x === null) delete ayar()[k]; else ayar()[k] = x; setTimeout(u.ciz, 0); } });

// Tuvali ekran yoğunluğuna göre kurar; sayfadan çıkınca döngü kendiliğinden durur
function tuval(en, boy, ad) {
  const c = h("canvas", { width: en * 2, height: boy * 2, class: "tuval", role: "img", "aria-label": ad, style: `aspect-ratio:${en}/${boy}` }), k = c.getContext("2d");
  k.scale(2, 2); k.lineJoin = k.lineCap = "round";
  return { c, k, en, boy };
}
function dongu(c, ciz) {
  let once = null, gorundu = false;
  const adim = (t) => { if (c.isConnected) gorundu = true; else if (gorundu) return; ciz(once === null ? 0 : Math.min(0.1, (t - once) / 1000)); once = t; requestAnimationFrame(adim); };
  requestAnimationFrame(adim);
}
const yazi = (k, m, x, y, { boy = 12, renk = BOYA.koyu, hiza = "left", kalin = false } = {}) => { k.font = `${kalin ? "600 " : ""}${boy}px system-ui, sans-serif`; k.fillStyle = renk; k.textAlign = hiza; k.fillText(m, x, y); };
const karis = (a, b, t) => `rgb(${a.map((v, i) => Math.round(v + (b[i] - v) * Math.min(1, Math.max(0, t)))).join(",")})`;
const metal = (k, R, acik = "#f7f9fa", koyu = "#8b989f") => { const g = k.createRadialGradient(-R * 0.35, -R * 0.35, R * 0.05, 0, 0, R); g.addColorStop(0, acik); g.addColorStop(1, koyu); return g; };
const bakir = (k, R) => { const g = k.createLinearGradient(R * 0.3, 0, R, 0); g.addColorStop(0, "#8a5530"); g.addColorStop(0.55, "#e3ab81"); g.addColorStop(1, "#a86c42"); return g; };
const SU = [26, 120, 160], SICAK = [194, 81, 12], ACIK = [150, 200, 218];

// ---- Çark çizimleri ----
function kanatliCark(k, x, y, R, aci, tip, acik, su) {  // üstten görünüş: salyangoz, yönlendirici kanatlar, çark
  k.save(); k.translate(x, y);
  k.beginPath(); for (let i = 0; i <= 80; i++) { const a = i / 80 * T, r = R * (1.62 + 0.42 * (1 - i / 80)); k.lineTo(r * Math.cos(a), r * Math.sin(a)); } k.lineTo(R * 2.9, 0); k.lineTo(R * 2.9, R * 0.0 + 1); k.closePath();
  k.fillStyle = "#cfe3ea"; k.fill();
  k.fillStyle = "#cfe3ea"; k.fillRect(R * 1.6, -R * 0.02, R * 1.3, -R * 0.0 + R * 0.44);
  k.strokeStyle = "#7d9aa5"; k.lineWidth = 1.5; k.stroke();
  for (const p of su) { k.fillStyle = `rgba(26,120,160,${p.s})`; k.beginPath(); k.arc(p.r * R * Math.cos(p.a), p.r * R * Math.sin(p.a), 1.8, 0, T); k.fill(); }
  const kanat = 16;
  for (let i = 0; i < kanat; i++) {  // kapalıyken kanatlar çembere teğet, açılınca içe döner
    const a = i / kanat * T; k.save(); k.rotate(a); k.translate(R * 1.32, 0); k.rotate(Math.PI / 2 + 0.08 + acik * 0.75);
    k.beginPath(); k.ellipse(0, 0, R * 0.27, R * 0.045, 0, 0, T); k.fillStyle = "#4d6570"; k.fill(); k.restore();
  }
  k.rotate(aci); k.beginPath(); k.arc(0, 0, R, 0, T); k.fillStyle = metal(k, R, "#ffffff", "#c3ccd1"); k.fill(); k.strokeStyle = BOYA.koyu; k.lineWidth = 1.5; k.stroke();
  const n = tip === "francis" ? 13 : 5;
  for (let i = 0; i < n; i++) {
    k.save(); k.rotate(i / n * T); k.beginPath();
    if (tip === "francis") { k.moveTo(R * 0.97, 0); k.quadraticCurveTo(R * 0.7, R * 0.12, R * 0.34, R * 0.3); k.lineTo(R * 0.42, R * 0.34); k.quadraticCurveTo(R * 0.74, R * 0.2, R * 0.97, 0); k.closePath(); k.fillStyle = i ? bakir(k, R) : BOYA.turuncu; k.fill(); k.lineWidth = 0.8; k.strokeStyle = "#5e3a20"; k.stroke(); }
    else { k.moveTo(R * 0.36, -R * 0.12); k.quadraticCurveTo(R * 0.8, -R * 0.42, R * 0.95, -R * 0.1); k.quadraticCurveTo(R * 0.98, R * 0.25, R * 0.36, R * 0.12); k.closePath(); k.fillStyle = i ? bakir(k, R) : BOYA.turuncu; k.fill(); k.lineWidth = 0.8; k.strokeStyle = "#5e3a20"; k.stroke(); }
    k.restore();
  }
  k.beginPath(); k.arc(0, 0, R * 0.3, 0, T); k.fillStyle = metal(k, R * 0.3, "#dfe6ea", "#4d5b64"); k.fill(); k.lineWidth = 1.2; k.strokeStyle = BOYA.koyu; k.stroke(); k.restore();
}
function kovaliCark(k, x, y, R, aci, jet, acik, tip, sapma, su) {  // Pelton ve çapraz akışlı: huzme çarka teğet gelir
  const kalin = R * (tip === "pelton" ? 0.16 : 0.42) * Math.sqrt(Math.max(0, acik));
  for (let j = 0; j < jet; j++) {
    k.save(); k.translate(x, y); k.rotate(j / jet * T);
    k.fillStyle = "#7d9aa5"; k.beginPath(); k.moveTo(-R * 2.1, R * 0.7); k.lineTo(-R * 1.45, R * 0.86); k.lineTo(-R * 1.45, R * 1.02); k.lineTo(-R * 2.1, R * 1.2); k.closePath(); k.fill();
    if (kalin > 0.3) { k.strokeStyle = "rgba(26,120,160,.75)"; k.lineWidth = kalin; k.beginPath(); k.moveTo(-R * 1.45, R * 0.94); k.lineTo(sapma ? -R * 1.0 : 0, R * (sapma ? 1.35 : 0.94)); k.stroke();
      for (const p of su) { k.fillStyle = `rgba(255,255,255,${p.s})`; k.fillRect(-R * 1.45 + p.r * R * (sapma ? 0.4 : 1.4), R * 0.94 + (p.a / T - 0.5) * kalin * 0.7, 5, 1.4); } }
    k.restore();
  }
  k.save(); k.translate(x, y); k.rotate(-aci); const n = tip === "pelton" ? 20 : 26;
  for (let i = 0; i < n; i++) { k.save(); k.rotate(i / n * T); k.fillStyle = i ? bakir(k, R) : BOYA.turuncu; k.beginPath(); if (tip === "pelton") { k.moveTo(R * 0.76, -R * 0.05); k.quadraticCurveTo(R * 0.94, -R * 0.15, R * 1.1, -R * 0.07); k.quadraticCurveTo(R * 1.03, R * 0.05, R * 0.76, R * 0.05); k.closePath(); } else k.rect(R * 0.68, -1.5, R * 0.3, 3); k.fill(); k.lineWidth = 0.8; k.strokeStyle = "#5e3a20"; k.stroke(); k.restore(); }
  k.beginPath(); k.arc(0, 0, R * (tip === "pelton" ? 0.8 : 0.66), 0, T); k.fillStyle = metal(k, R, "#ffffff", "#c3ccd1"); k.fill(); k.strokeStyle = BOYA.koyu; k.lineWidth = 1.5; k.stroke(); k.beginPath(); k.moveTo(0, 0); k.lineTo(R * 0.6, 0); k.stroke();
  k.beginPath(); k.arc(0, 0, R * 0.16, 0, T); k.fillStyle = BOYA.koyu; k.fill(); k.restore();
}
function taneler(n) { return Array.from({ length: n }, () => ({ r: 1 + Math.random(), a: Math.random() * T, s: 0.25 + 0.6 * Math.random() })); }
const havali = (tip) => tip === "pelton" || tip === "capraz";
function tanelerAksin(su, tip, hiz, dt) {
  for (const p of su) {
    if (havali(tip)) { p.r = p.r > 1 ? 0 : p.r + dt * 1.6; continue; }
    p.a += dt * hiz * 1.4 / p.r; p.r -= dt * hiz * 0.22; if (p.r < 1) { p.r = 1.6 + 0.4 * Math.random(); p.a = Math.random() * T; }
  }
}

// ---- Santral dinamiği ekranı ----
const OLAY = {
  yuk_atma: ["Şebeke koparsa", "Hat arızalanır, jeneratörün yükü bir anda gider. Türbin hızlanır, su kapatılır, boruda basınç yükselir."],
  takili: ["Vana takılı kalırsa", "Şebeke koptu ama vana kapanmıyor: türbin ambalman hızına çıkar. En kötü durumdur."],
  yuk_degisimi: ["Talep değişirse", "Santral bir bölgeyi tek başına besliyor. Talep değişince regülatör suyu ayarlar, frekans bir süre sapar."],
  devreye_alma: ["Devreye alma", "Duran ünite döndürülür, şebekeye bağlanır ve yüke çıkar."],
};
let olay = "yuk_atma";

function santralTuvali(r) {
  const EN = 900, BOY = 330, { c, k } = tuval(EN, BOY, "Göl, boru ve türbinin canlandırması"), n = r.saat_s.length, son = r.saat_s[n - 1], su = taneler(havali(r.tip) ? 14 : 90);
  let t = 0, oynuyor = !sakin(), aci = 0;
  const enSapma = Math.max(1, ...r.boru_m.flatMap((satir) => satir.map((v, j) => Math.abs(v - r.boru_m[0][j]))));
  const surgu = h("input", { type: "range", min: 0, max: son, step: son / 1000, value: 0, "aria-label": "Olayın kaçıncı saniyesi", oninput: () => { t = +surgu.value; oynuyor = false; dugme.textContent = "Oynat"; } });
  const dugme = h("button", { class: "ana", onclick: () => { oynuyor = !oynuyor; if (oynuyor && t >= son) t = 0; dugme.textContent = oynuyor ? "Durdur" : "Oynat"; } }, oynuyor ? "Durdur" : "Oynat");
  const hizlar = r.olay === "devreye_alma" ? 6 : r.olay === "yuk_degisimi" ? 4 : 1, saat = h("span", { class: "not" });
  const px = (x) => 175 + x * 400, py = (x) => 96 + x * 150;  // boru ekseni
  dongu(c, (dt) => {
    if (oynuyor) { t += dt * hizlar; if (t >= son) { t = son; oynuyor = false; dugme.textContent = "Baştan oynat"; } surgu.value = t; }
    let i = r.saat_s.findIndex((v) => v >= t); if (i < 0) i = n - 1;
    const hiz = r.hiz[i], acik = r.aciklik[i], debi = Math.max(0, r.debi[i]), boru = r.boru_m[i], ilk = r.boru_m[0], sapma = r.saptirici && r.olay === "yuk_atma" && t > 0.3;
    aci += dt * hiz * (oynuyor || t >= son ? 1 : 0) * T * 0.45; tanelerAksin(su, r.tip, oynuyor ? debi : 0, dt);
    saat.textContent = `${sayi(t, 1)} saniye${hizlar > 1 ? ` (${hizlar} kat hızlı)` : ""}`;
    k.clearRect(0, 0, EN, BOY); k.fillStyle = "#eef4f5"; k.fillRect(0, 0, EN, BOY);
    k.fillStyle = "#b9c7bd"; k.beginPath(); k.moveTo(0, 170); k.lineTo(165, 150); k.lineTo(600, 292); k.lineTo(EN, 300); k.lineTo(EN, BOY); k.lineTo(0, BOY); k.closePath(); k.fill();
    k.fillStyle = "#1a78a0"; k.beginPath(); k.moveTo(0, 52); k.lineTo(150, 52); k.lineTo(150, 152); k.lineTo(0, 170); k.closePath(); k.fill();
    k.fillStyle = "#d9d4c7"; k.beginPath(); k.moveTo(150, 36); k.lineTo(168, 36); k.lineTo(196, 164); k.lineTo(150, 164); k.closePath(); k.fill();
    // Boru: renk, başlangıca göre basınç değişimi
    k.lineWidth = 20; k.strokeStyle = "#4d6570"; k.beginPath(); k.moveTo(px(-0.06), py(-0.06)); k.lineTo(px(1), py(1)); k.stroke();
    for (let j = 0; j < boru.length - 1; j++) {
      const d = ((boru[j] - ilk[j]) + (boru[j + 1] - ilk[j + 1])) / 2 / enSapma, x0 = j / (boru.length - 1), x1 = (j + 1) / (boru.length - 1);
      k.lineWidth = 14; k.strokeStyle = d >= 0 ? karis(ACIK, SICAK, d) : karis(ACIK, [10, 50, 90], -d); k.beginPath(); k.moveTo(px(x0), py(x0)); k.lineTo(px(x1), py(x1)); k.stroke();
    }
    // Basınç çizgisi: boru boyunca suyun yükselebileceği seviye
    const yuk = (m) => 52 - (m - r.brut_m) / enSapma * 36;
    k.setLineDash([5, 4]); k.lineWidth = 1.2; k.strokeStyle = BOYA.soluk; k.beginPath(); k.moveTo(150, 52); k.lineTo(px(1), 52); k.stroke(); k.setLineDash([]);
    k.lineWidth = 2.5; k.strokeStyle = BOYA.turuncu; k.beginPath(); boru.forEach((m, j) => k.lineTo(px(j / (boru.length - 1)), Math.min(150, Math.max(8, yuk(m))))); k.stroke();
    yazi(k, "Basınç çizgisi", 205, 72, { renk: BOYA.turuncu }); yazi(k, "Göl", 60, 90, { renk: "#fff", kalin: true, boy: 14 });
    k.fillStyle = "#fff"; k.strokeStyle = "#8a9aa0"; k.lineWidth = 1.5; k.fillRect(585, 128, 200, 172); k.strokeRect(585, 128, 200, 172);
    if (havali(r.tip)) kovaliCark(k, 690, 214, 40, aci, r.tip === "pelton" ? 2 : 1, acik, r.tip, sapma, su); else kanatliCark(k, 676, 220, 36, aci, r.tip, acik, su);
    k.strokeStyle = r.elektrik[i] > 0.01 ? "#1f8a4c" : "#b3261e"; k.lineWidth = 3; k.beginPath(); k.moveTo(785, 160); k.lineTo(830, 160); if (r.elektrik[i] > 0.01) k.lineTo(EN, 160); else { k.lineTo(848, 142); k.moveTo(856, 160); k.lineTo(EN, 160); } k.stroke();
    yazi(k, r.elektrik[i] > 0.01 ? r.olay === "yuk_degisimi" ? "Bölgeyi besliyor" : "Şebekeye bağlı" : "Şebekeden ayrı", EN - 6, 186, { hiza: "right", renk: r.elektrik[i] > 0.01 ? "#17683a" : "#b3261e", kalin: true });
    const gost = [["Hız", `%${sayi(100 * hiz)}`, `${sayi(hiz * r.devir_dk)} devir/dk`], ["Türbin önü basıncı", `${sayi(r.basinc_m[i])} m`, `gölün %${sayi(100 * r.basinc_m[i] / r.brut_m)}'i`], ["Vana açıklığı", `%${sayi(100 * acik)}`, `su %${sayi(100 * debi)}`], ["Elektrik", `${birimli(r.elektrik[i] * r.mw, "MW", 1)}`, ""]];
    gost.forEach(([a, b, d], j) => { const x = 590 + (j % 2) * 156, y = 22 + (j >> 1) * 52; yazi(k, a, x, y, { boy: 11.5, renk: "#4d6570" }); yazi(k, b, x, y + 21, { boy: 19, kalin: true, renk: j === 0 && hiz > 1.3 ? "#b3261e" : BOYA.koyu }); yazi(k, d, x + 66, y + 21, { boy: 11, renk: "#4d6570" }); });
  });
  return h("section", { class: "kart" }, c, h("div", { class: "oynatici" }, dugme, surgu, saat));
}

function sonucMetni(r, a) {
  const hizP = 100 * (r.en_yuksek_hiz - 1), basP = 100 * r.basinc_artisi, L = [];
  if (r.olay === "yuk_atma") {
    const iyi = basP <= 100 * (a.izin_basinc ?? 0.3) && hizP <= 100 * (a.izin_hiz ?? 0.5);
    L.push(h("p", { class: iyi ? "bilgi iyi" : "bilgi" }, `Hız en çok %${sayi(hizP)}, basınç en çok %${sayi(basP)} artar. ` + (iyi ? "İkisi de sınırın içinde." : r.uygun ? `Vanayı ${sayi(r.uygun[0], 1)} ile ${sayi(r.uygun[1], 1)} saniye arasında kapatırsanız ikisi de sınırın içinde kalır.` : r.gereken_tm_s ? `Hiçbir kapanma süresi iki sınırı birden tutmuyor. Vanayı ${sayi(r.en_kisa_basinc_s, 1)} saniyede kapatıp ünitenin atalet süresini ${sayi(r.gereken_tm_s, 1)} saniyeye çıkarın (volan ekleyin), boruyu genişletin veya denge bacası ekleyin.` : "Kapanma süresini değiştirmek yetmiyor. Boru bu akış için çok uzun veya dar: denge bacası ya da basınç tahliye vanası gerekir.")));
  } else if (r.olay === "takili") L.push(h("p", { class: "bilgi" }, `Hız anma hızının ${sayi(r.en_yuksek_hiz, 2)} katına, ${sayi(r.en_yuksek_hiz * r.devir_dk)} devir/dakikaya çıkar. Dönen parçalara gelen kuvvet ${sayi(r.en_yuksek_hiz ** 2, 1)} katına çıkar. Jeneratör bu hıza dayanacak şekilde alınmalı, borunun başına ayrıca acil kapama vanası konmalıdır.`));
  else if (r.olay === "yuk_degisimi") L.push(h("p", { class: r.kararli ? "bilgi iyi" : "bilgi" }, r.kararli ? `Frekans en çok ${sayi(50 * Math.max(1 - r.en_dusuk_hiz, r.en_yuksek_hiz - 1), 1)} Hz sapar, ${sayi(r.durulma_s)} saniyede durulur ve ${sayi(50 * r.son_hiz, 2)} Hz'te kalır.` : "Frekans durulmuyor: bu santral bu ayarla bir bölgeyi tek başına besleyemez. Borudaki su, ünitenin ataletine göre fazla ağır. Atalet süresini artırın, boruyu genişletin veya yük değişimini küçültün. Büyük şebekeye bağlıyken bu sorun olmaz."));
  else L.push(h("p", { class: r.senkron_s ? "bilgi iyi" : "bilgi" }, r.senkron_s ? `Ünite ${sayi(r.senkron_s)} saniyede şebekeye bağlanır, ${sayi(r.saat_s.at(-1) - 10)} saniyede istenen yüke çıkar. Bağlanana kadar akan su elektrik üretmez.` : "Hız durulmadığı için ünite şebekeye bağlanamadı. Atalet süresini artırın veya vanayı daha yavaş açın."));
  return L;
}
export function dinamikEkrani() {
  const a = ayar(), yer = h("div", {}), ust = h("div", {}), st = u.proje().santraller[u.secili()].santral, boruVar = st.makine?.boru_capi_m, ornek = { boru_capi_m: +Math.sqrt(st.turbin_maks_m3s / Math.PI).toFixed(1) || 0.5, boru_boyu_m: Math.max(100, Math.round(3 * st.net_dusu_m)) };
  const uniteSec = uniteSecimi();
  const sec = h("div", { class: "secmeli", role: "group", "aria-label": "Olay" }, Object.entries(OLAY).map(([k, [ad]]) => h("button", { "aria-pressed": String(k === olay), onclick: () => { olay = k; u.ciz(); } }, ad)));
  const yuzde = (k, ad, varsayilan, ek = {}) => alan(k, { ad, birim: "%", carpan: 0.01, alt: 5, ust: 100, varsayilan, ...ek });
  const form = kart("Ayarlar", uniteSec, uniteSec && not("Ortak borudaki suyun tamamı birlikte değişir; hız ve atalet bu ünitenindir."),
    olay === "yuk_degisimi" ? [yuzde("yuk", "Önceki talep", 0.6), yuzde("hedef", "Yeni talep", 0.7)] : [yuzde("yuk", olay === "devreye_alma" ? "Çıkılacak yük" : "Olay anındaki yük", 1)],
    olay !== "takili" && alan("kapanma_s", { ad: "Vananın kapanma süresi", birim: "s", alt: 0.5, ust: 300, varsayilan: 6 }),
    (olay === "yuk_degisimi" || olay === "devreye_alma") && alan("acilma_s", { ad: "Vananın açılma süresi", birim: "s", alt: 0.5, ust: 300, varsayilan: 10 }),
    olay === "yuk_degisimi" && alan("droop", { ad: "Regülatör eğimi (droop)", birim: "%", carpan: 0.01, alt: 0.5, ust: 20, varsayilan: 0.04 }),
    alan("tm_s", { ad: "Atalet süresi Tm", birim: "s", alt: 0.2, ust: 60, bos: true, ipucu: "Ünitenin duruştan anma hızına anma torkuyla çıkma süresi. Boşsa güce göre tahmin edilir." }),
    olay === "takili" && alan("ambalman", { ad: "Ambalman hızı oranı", birim: "kat", alt: 1.2, ust: 4, bos: true, ipucu: "Boşsa türbin tipine göre alınır." }),
    olay === "yuk_atma" && [yuzde("izin_hiz", "İzin verilen hız artışı", 0.5, { ust: 200 }), yuzde("izin_basinc", "İzin verilen basınç artışı", 0.3, { ust: 200 })]);
  (async () => {
    try {
      const g = { ...a, olay, yuk: a.yuk ?? (olay === "yuk_degisimi" ? 0.6 : 1), hedef: a.hedef ?? 0.7 }, ham = hesapGirdisi(), r = await u.istek("dinamik", { ...ham, santral: boruVar ? ham.santral : { ...ham.santral, makine: { ...ham.santral.makine, ...ornek } }, dinamik: g }), t = r.saat_s, cizgi = (ad, dizi, renk, k = 1) => ({ ad, renk, noktalar: t.map((x, i) => [x, dizi[i] * k]) });
      ust.replaceChildren(...sonucMetni(r, a), santralTuvali(r));
      yer.replaceChildren(
        h("div", { class: "olculer" }, olcu("Suyun hızlanma süresi Tw", sayi(r.tw_s, 1), "s"), olcu(r.tm_varsayim ? "Atalet süresi Tm (tahmin)" : "Atalet süresi Tm", sayi(r.tm_s, 1), "s"), olcu("Tm / Tw", sayi(r.tm_s / Math.max(r.tw_s, 1e-6), 1)), olcu("Anma hızı", sayi(r.devir_dk), "devir/dk")),
        h("div", { class: "ikili" },
          kart(null, egri({ baslik: olay === "yuk_degisimi" ? "Frekans" : "Türbinin hızı", birim: olay === "yuk_degisimi" ? "Hz" : "%, anma hızına göre", xBirim: "s", basamak: olay === "yuk_degisimi" ? 2 : 0, xBasamak: 0, sifirdan: olay === "devreye_alma", seriler: [cizgi("Hız", r.hiz, RENK.turuncu, olay === "yuk_degisimi" ? 50 : 100)], yatay: olay === "yuk_atma" ? [["izin verilen", 100 * (1 + (a.izin_hiz ?? 0.5))]] : [["anma", olay === "yuk_degisimi" ? 50 : 100]] })),
          kart(null, egri({ baslik: "Türbinin önündeki basınç", birim: "m su", xBirim: "s", basamak: 0, xBasamak: 0, sifirdan: false, seriler: [cizgi("Basınç", r.basinc_m, RENK.mavi)], yatay: [["durgun su", r.brut_m], ...(olay === "yuk_atma" ? [["izin verilen", r.brut_m * (1 + (a.izin_basinc ?? 0.3))]] : [])] })),
          kart(null, egri({ baslik: "Vana açıklığı ve su", birim: "%, tam debiye göre", xBirim: "s", basamak: 0, xBasamak: 0, seriler: [cizgi("Vana", r.aciklik, RENK.koyu, 100), cizgi("Su", r.debi, RENK.mavi, 100)] })),
          r.tarama ? kart(null, egri({ baslik: "Vanayı kaç saniyede kapatmalı?", birim: "% artış", xBirim: "s, kapanma süresi", basamak: 0, xBasamak: 0, logX: true, seriler: [{ ad: "Hız", renk: RENK.turuncu, noktalar: r.tarama.map((x) => [x[0], 100 * x[2]]) }, { ad: "Basınç", renk: RENK.mavi, noktalar: r.tarama.map((x) => [x[0], 100 * x[1]]) }], dikey: [["şimdiki", a.kapanma_s ?? 6]], not: r.saptirici ? "Pelton'da saptırıcı suyu 1,5 saniyede çarktan ayırır; bu yüzden iğne yavaş kapanabilir." : "Hızlı kapatmak basıncı, yavaş kapatmak hızı yükseltir. İkisinin de sınırın altında kaldığı aralık seçilir." }))
            : kart(null, egri({ baslik: "Güç", birim: "MW", xBirim: "s", basamak: 1, xBasamak: 0, seriler: [cizgi("Çarkın gücü", r.guc, RENK.turuncu, r.mw), cizgi("Elektrik", r.elektrik, RENK.mavi, r.mw)] }))));
    } catch (e) { yer.replaceChildren(h("p", { class: "bilgi hata" }, e.message)); }
  })();
  return [baslik("dinamik", "Santral dinamiği"), sec, not(OLAY[olay][1] + " Bütün üniteler aynı anda etkilenir sayılır."),
    !boruVar && h("div", { class: "bilgi ust" }, h("span", {}, `Modelde boru ölçüsü yok. Şimdilik ${sayi(ornek.boru_capi_m, 1)} m çapında, ${sayi(ornek.boru_boyu_m)} m uzunluğunda örnek boruyla hesaplanıyor.`), h("button", { onclick: () => u.git("suyolu") }, "Kendi borumu gir")),
    ust, h("div", { class: "sol-form" }, form, yer)];
}

// ---- Türbinin içi ----
const BOLGE = {
  duzgun: ["iyi", "Su çarktan neredeyse dönmeden çıkar. Titreşim azdır."],
  girdap: ["", "Çok az su: kanatların arasında girdaplar oluşur, titreşim ve aşınma artar. Uzun süre çalıştırmayın."],
  halat: ["", "Çarkın altında dönen bir su halatı oluşur. Boruda basınç ve güç salınır. Bu yükte uzun süre çalıştırmaktan kaçının."],
  ust_halat: ["", "Zayıf bir girdap halatı görülebilir. Genellikle çalıştırılabilir, titreşim ölçülmelidir."],
  ters: ["", "Su en iyi noktadan fazla: çıkışta çarkın tersine döner. Verim düşer, güç salınabilir."],
};
let yuk = 0.8;
function carkTuvali(r, satir) {
  const EN = 560, BOY = 320, { c, k } = tuval(EN, BOY, "Türbin çarkı ve çarkın altındaki akış"), su = taneler(havali(r.tip) ? 24 : 170), damla = Array.from({ length: 90 }, () => ({ y: Math.random(), x: Math.random() * 2 - 1 }));
  let aci = 0, donus = 0, oynuyor = !sakin();
  c.addEventListener("click", () => { oynuyor = !oynuyor; });
  dongu(c, (dt) => {
    const x = satir(), d = oynuyor ? dt : 0; aci += d * T * 0.4; donus += d * T * 0.4 * 0.3; tanelerAksin(su, r.tip, 0.3 + x.yuk, d);
    k.clearRect(0, 0, EN, BOY); k.fillStyle = "#eef4f5"; k.fillRect(0, 0, EN, BOY);
    if (havali(r.tip)) { kovaliCark(k, 280, 160, 74, aci, r.tip === "pelton" ? u.proje().santraller[u.secili()].santral.makine?.jet_sayisi ?? 2 : 1, x.yuk, r.tip, false, su); yazi(k, r.tip === "pelton" ? "Yandan görünüş: huzme, kova hızının yaklaşık iki katıyla gelir" : "Yandan görünüş: su çarkı iki kez geçer", 12, BOY - 10, { renk: "#4d6570" }); return; }
    kanatliCark(k, 160, 160, 68, aci, r.tip, x.yuk, su); yazi(k, "Üstten: salyangoz, kanatlar, çark", 12, BOY - 10, { renk: "#4d6570" });
    // Emme borusu, yandan
    const X = 465, y0 = 62, y1 = 285, yari = (y) => 40 + (y - y0) / (y1 - y0) * 26; k.beginPath(); k.moveTo(X - yari(y0), y0); k.lineTo(X - yari(y1), y1); k.lineTo(X + yari(y1), y1); k.lineTo(X + yari(y0), y0); k.closePath(); k.fillStyle = "#cfe3ea"; k.fill(); k.strokeStyle = "#7d9aa5"; k.lineWidth = 1.5; k.stroke();
    k.fillStyle = BOYA.turuncu; k.fillRect(X - 42, 40, 84, 20); k.fillStyle = BOYA.koyu; k.fillRect(X - 6, 12, 12, 28);
    const sw = x.cu2 / x.cm; k.fillStyle = "rgba(26,120,160,.6)";
    for (const p of damla) { p.y += d * (0.2 + 0.5 * x.yuk); if (p.y > 1) p.y = 0; const y = y0 + p.y * (y1 - y0), f = Math.asin(p.x) + (p.y * 3.2 * sw) + donus * Math.sign(sw) * Math.min(1, Math.abs(sw)); k.beginPath(); k.arc(X + Math.sin(f) * yari(y) * 0.92, y, 1.7, 0, T); k.fill(); }
    if (x.bolge === "halat" || x.bolge === "ust_halat") {  // girdap halatı: aşağı doğru genişleyen sarmal
      const g = x.bolge === "halat" ? 1 : 0.4; k.strokeStyle = "rgba(255,255,255,.95)"; k.lineWidth = 9 * g + 2; k.beginPath(); for (let i = 0; i <= 60; i++) { const p = i / 60; k.lineTo(X + Math.sin(p * 9 - donus * 3) * p * 34 * g, y0 + p * (y1 - y0) * 0.86); } k.stroke(); k.strokeStyle = "rgba(16,38,46,.35)"; k.lineWidth = 1; k.stroke();
    } else if (x.bolge === "ters") { k.fillStyle = "rgba(255,255,255,.95)"; k.beginPath(); k.moveTo(X - 9, y0); k.quadraticCurveTo(X - 16 - 4 * Math.sin(donus * 6), y0 + 60, X, y0 + 105); k.quadraticCurveTo(X + 16 + 4 * Math.sin(donus * 6), y0 + 60, X + 9, y0); k.fill(); }
    else if (x.bolge === "girdap") { k.strokeStyle = "rgba(255,255,255,.95)"; k.lineWidth = 2; for (let j = -2; j <= 2; j++) { k.beginPath(); for (let i = 0; i <= 14; i++) k.lineTo(X + j * 14 + 4 * Math.sin(i * 0.9 + aci + j), y0 + i * 6); k.stroke(); } }
    yazi(k, "Yandan: emme borusu", X, BOY - 10, { hiza: "center", renk: "#4d6570" });
  });
  return c;
}
function ucgen(r, x) {  // giriş hız üçgeni: çark hızı u, suyun hızı c, çarka göre su hızı w
  const EN = 480, BOY = 200, ok = (ad, x0, y0, x1, y1, renk, dx, dy, m) => [s("line", { x1: x0, y1: y0, x2: x1, y2: y1, stroke: renk, "stroke-width": 3, "marker-end": `url(#ok-${ad})` }), s("text", { x: (x0 + x1) / 2 + dx, y: (y0 + y1) / 2 + dy, "text-anchor": "middle", class: "kalin" }, m)];
  const cu = havali(r.tip) ? x.c1 : x.cu1, cm = havali(r.tip) ? 0 : x.cm, olcek = Math.min((EN - 120) / Math.max(x.u1, cu, x.u1 - cu + 1), 120 / Math.max(cm, 1)), O = [60, 160], C = [60 + cu * olcek, 160 - cm * olcek], U = [60 + x.u1 * olcek, 160];
  const uc = (ad, renk) => s("marker", { id: `ok-${ad}`, viewBox: "0 0 10 10", refX: 9, refY: 5, markerWidth: 5, markerHeight: 5, orient: "auto-start-reverse" }, s("path", { d: "M0 0L10 5L0 10z", fill: renk }));
  const defs = s("defs", {}, uc("c", RENK.mavi), uc("u", RENK.koyu), uc("w", RENK.turuncu)), hz = (v) => `${sayi(v, 1)} m/s`;
  if (havali(r.tip)) return s("svg", { viewBox: `0 0 ${EN} 150`, role: "img", "aria-label": "Su ve kova hızları" }, defs, ...ok("c", 60, 40, 60 + x.c1 * olcek, 40, RENK.mavi, 0, -9, `Su huzmesi ${hz(x.c1)}`), ...ok("u", 60, 85, 60 + x.u1 * olcek, 85, RENK.koyu, 0, -9, `Kova ${hz(x.u1)}`), ...ok("w", 60 + x.u1 * olcek, 125, 60 + x.c1 * olcek, 125, RENK.turuncu, 0, -9, `Kovaya göre su ${hz(x.w1)}`));
  return s("svg", { viewBox: `0 0 ${EN} ${BOY}`, role: "img", "aria-label": "Çark girişinde hız üçgeni" }, defs, ...ok("u", ...O, ...U, RENK.koyu, 0, 24, `Çark u = ${hz(x.u1)}`), ...ok("c", ...O, ...C, RENK.mavi, -8, -12, `Su c = ${hz(x.c1)}`), ...ok("w", ...U, ...C, RENK.turuncu, 34, -4, `w = ${hz(x.w1)}`));
}
export function turbinIciEkrani() {
  const yer = h("div", {}), uniteSec = uniteSecimi();
  (async () => {
    try {
      const r = await u.istek("turbin_ici", { ...hesapGirdisi(), dinamik: { unite: ayar().unite ?? null, devir_dk: ayar().devir_dk ?? null, kot_m: ayar().kot_m ?? null } }), bul = () => r.satirlar.reduce((a, b) => Math.abs(b.yuk - yuk) < Math.abs(a.yuk - yuk) ? b : a);
      const degisen = h("div", {}), ucgenYeri = h("div", { class: "grafik" }), yaz = h("b", {});
      const guncelle = () => {
        const x = bul(), [sinif, metin] = BOLGE[x.bolge]; yaz.textContent = `%${sayi(100 * x.yuk)}`;
        degisen.replaceChildren(h("p", { class: `bilgi ${sinif}` }, havali(r.tip) ? "Çark havada döner: girdap halatı ve emme borusu yoktur. Kısmi yükte de düzgün çalışır." : r.tip === "kaplan" ? "Kaplan'ın çark kanatları da döner ve suya uyum sağlar. Bu yüzden kısmi yükte girdap azdır." : metin),
          h("div", { class: "olculer" }, olcu("Bir ünitenin gücü", ...birimIkili(x.mw, "MW", x.mw < 10 ? 2 : 1)), olcu("Verim", "%" + sayi(100 * x.verim, 1)), havali(r.tip) ? olcu(r.tip === "pelton" ? "Huzme kalınlığı" : "Su hızı", r.tip === "pelton" ? sayi(100 * x.huzme_m, 1) : sayi(x.c1, 1), r.tip === "pelton" ? "cm" : "m/s") : olcu("Çıkışta suyun dönmesi", sayi(x.cu2, 1), "m/s")));
        ucgenYeri.replaceChildren(ucgen(r, x));
      };
      const surgu = h("input", { type: "range", min: 10, max: 100, step: 5, value: 100 * yuk, "aria-label": "Yük, yüzde", oninput: () => { yuk = surgu.value / 100; guncelle(); } });
      guncelle();
      const f = r.halat_hz, kur = r.kurulum_m;
      yer.replaceChildren(kart("Ölçülü kesit", turbinKesiti({ ...r, jet: u.proje().santraller[u.secili()].santral.makine?.jet_sayisi ?? 2 }), not(`Çark çapı ve devir düşü ile debiden bulunur; kesin ölçüyü üretici verir.${r.kurulum_m == null ? "" : " Kuyruk suyu, kavitasyon olmayan sınır konumda çizildi."}`)),
        h("div", { class: "ikili" }, h("section", { class: "kart" }, h("h2", {}, `${TIP[r.tip]} türbin, içeriden`), carkTuvali(r, bul), h("label", { class: "oynatici" }, h("span", {}, "Su miktarı ", yaz), surgu), not("Dönüş, görülebilsin diye yavaşlatılmıştır. Durdurmak için resme tıklayın.")),
        h("section", { class: "kart" }, h("h2", {}, "Suyun çarkı döndürmesi"), degisen, ucgenYeri, not(havali(r.tip) ? "Kova, su huzmesinin yaklaşık yarı hızında dönünce suyun enerjisinin çoğunu alır." : "Su, çarkın dönme yönünde ne kadar hızlı girip ne kadar dönmeden çıkarsa o kadar çok güç verir (Euler denklemi)."))),
        h("div", { class: "olculer" }, olcu("Anma hızı", sayi(r.devir_dk), "devir/dk"), olcu("Çark çapı", sayi(r.cap_m, 2), "m"), olcu("Ambalman hızı", sayi(r.devir_dk * r.ambalman), "devir/dk"), kur === null ? null : olcu("En yüksek kurulum", sayi(kur, 1), "m"), f && olcu("Girdap halatı titreşimi", `${sayi(f[0], 1)}-${sayi(f[1], 1)}`, "Hz"), r.boru_hz && olcu("Borunun kendi titreşimi", sayi(r.boru_hz, 2), "Hz")),
        ...(r.rezonans ? [bilgi(`Girdap halatının titreşimi, borunun kendi titreşimine veya onun 3 ve 5 katına denk gelebilir. Kısmi yükte basınç salınımı büyüyebilir; üreticiden bu yükler için ölçüm isteyin.`)] : []),
        h("div", { class: "ikili" }, kart(null, egri({ baslik: "Yüke göre verim", birim: "%", xBirim: "% su", basamak: 1, xBasamak: 0, seriler: [{ ad: "Verim", renk: RENK.mavi, noktalar: r.satirlar.map((x) => [100 * x.yuk, 100 * x.verim]) }], dikey: [["en iyi nokta", 100 * r.en_iyi_yuk]] })),
          havali(r.tip) ? kart("Seçilen hız ve çap", alan("devir_dk", { ad: "Anma hızı", birim: "devir/dk", alt: 30, ust: 3000, bos: true }), not("Boşsa düşüye uygun hız seçilir. 50 Hz için hız 3000'in tam sayıya bölümüdür."))
            : kart("Seçilen hız ve kurulum", alan("devir_dk", { ad: "Anma hızı", birim: "devir/dk", alt: 30, ust: 3000, bos: true }), alan("kot_m", { ad: "Santralin deniz seviyesinden yüksekliği", birim: "m", alt: 0, ust: 5000, bos: true }),
              not("Boşsa düşüye uygun hız seçilir."), sinirNotu(`${kur < 0 ? `Kavitasyon olmaması için çark kuyruk suyunun en az ${sayi(-kur, 1)} m altına konmalı.` : `Çark kuyruk suyundan en çok ${sayi(kur, 1)} m yukarı konabilir; daha yüksekte kavitasyon başlar.`}`))));
    } catch (e) { yer.replaceChildren(h("p", { class: "bilgi hata" }, e.message)); }
  })();
  return [baslik("turbinici", "Türbinin içi", h("button", { onclick: () => u.git("turbin") }, "Türbin tipini değiştir")), uniteSec && h("div", { class: "sol-form" }, kart(null, uniteSec), h("div", {})), yer];
}
