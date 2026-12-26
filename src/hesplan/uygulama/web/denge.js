// Denge bacası ekranı ve su darbesinin hareketli çizimi. Kurallar: docs/kararlar/0023-denge-bacasi.md
import { egri, h, RENK, sayi } from "./grafik.js";
import { baslik, bilgi, boruOner, hesapGirdisi, kart, not, olcu, secim, tesis } from "./ekranlar.js";
import { birimli } from "./olcu.js";

let u;
export const bagla = (uygulama) => { u = uygulama; };
const OLAY = [["kapanma", "Türbin tam yükten kapanıyor"], ["acilma", "Türbin sıfırdan tam yüke çıkıyor"], ["yarim", "Yarım yükten tam yüke çıkıyor"]];
const AD = Object.fromEntries(OLAY);

// Oynat, durdur ve hız düğmeli çizim. ciz(k, EN, BOY, t): t saniyedeki görüntü
function oynatici(EN, BOY, sure, hizlar, etiket, ciz) {
  const c = h("canvas", { width: 2 * EN, height: 2 * BOY, class: "oynatici", role: "img", "aria-label": etiket }), k = c.getContext("2d"), saat = h("span", { class: "not", style: "margin:0;min-width:110px" }), cubuk = h("input", { type: "range", min: 0, max: 1000, value: 0, "aria-label": "Zaman" });
  let t = 0, hiz = hizlar[0][0], oynuyor = !matchMedia("(prefers-reduced-motion: reduce)").matches, once = null, gorundu = false;
  const goster = () => { k.setTransform(2, 0, 0, 2, 0, 0); k.clearRect(0, 0, EN, BOY); ciz(k, EN, BOY, t); saat.textContent = `${sayi(t, sure < 60 ? 2 : 0)} / ${sayi(sure, sure < 60 ? 1 : 0)} s`; cubuk.value = 1000 * t / sure; };
  const dugme = h("button", { onclick: () => { oynuyor = !oynuyor; once = null; dugme.textContent = oynuyor ? "Durdur" : "Oynat"; } }, oynuyor ? "Durdur" : "Oynat"), hizSec = h("select", { "aria-label": "Hız", onchange: () => { hiz = +hizSec.value; } }, hizlar.map(([v, ad]) => h("option", { value: v }, ad)));
  cubuk.addEventListener("input", () => { t = cubuk.value / 1000 * sure; oynuyor = false; dugme.textContent = "Oynat"; goster(); });
  const adim = (z) => { if (c.isConnected) gorundu = true; else if (gorundu) return; if (oynuyor) { if (once !== null) t = (t + Math.min(0.1, (z - once) / 1000) * hiz) % sure; once = z; goster(); } requestAnimationFrame(adim); };
  goster(); requestAnimationFrame(adim);
  return h("div", {}, c, h("div", { class: "ust" }, dugme, hizSec, h("div", { style: "flex:1" }, cubuk), saat));
}
const yaz = (k, metin, x, y, hiza = "left", kalin = false) => { k.font = `${kalin ? 600 : 400} 13px system-ui, sans-serif`; k.fillStyle = RENK.koyu; k.textAlign = hiza; k.fillText(metin, x, y); };
const karis = (a, b, t) => `rgb(${a.map((v, i) => Math.round(v + (b[i] - v) * Math.min(1, t))).join(",")})`;
const ara = (xs, ys, x) => { let i = 1; while (i < xs.length - 1 && xs[i] < x) i++; const f = Math.min(1, Math.max(0, (x - xs[i - 1]) / (xs[i] - xs[i - 1] || 1))); return ys[i - 1] + f * (ys[i] - ys[i - 1]); };

// Basınç dalgasının boruda gidip gelmesi: renk durgun suya göre artış veya azalış, üstteki çizgi basınç yüksekliği
export function dalgaCizimi(d, brut, kapanma) {
  const D = d.dalga, sure = D.at(-1)[0], n = D[0][1].length, enCok = Math.max(...D.map((x) => Math.max(...x[1]))), enAz = Math.min(0, ...D.map((x) => Math.min(...x[1]))), genlik = Math.max(1, enCok - brut, brut - Math.max(enAz, 0)), hizlar = [[sure / 12, "Yavaş"], [sure / 5, "Hızlı"], [1, "Gerçek hız"]];
  return h("div", {}, oynatici(900, 270, sure, hizlar, "Boruda basınç dalgası", (k, EN, BOY, t) => {
    let i = D.findIndex((x) => x[0] >= t); if (i < 1) i = 1;
    const f = Math.min(1, Math.max(0, (t - D[i - 1][0]) / (D[i][0] - D[i - 1][0] || 1))), H = D[i][1].map((v, j) => D[i - 1][1][j] + f * (v - D[i - 1][1][j]));
    const x0 = 130, x1 = 780, x = (j) => x0 + (x1 - x0) * j / (n - 1), y = (v) => 20 + (enCok * 1.05 - v) / (enCok * 1.05 - enAz) * (BOY - 50), kot = (j) => y(brut * 0.94 * (1 - j / (n - 1)));
    k.fillStyle = "#4b9dbd"; k.fillRect(0, y(brut), x0, BOY - y(brut)); k.fillStyle = "#d9dfd8"; k.beginPath(); k.moveTo(x0, kot(0) + 10); k.lineTo(x1, kot(n - 1) + 10); k.lineTo(EN, kot(n - 1) + 10); k.lineTo(EN, BOY); k.lineTo(x0, BOY); k.fill();
    k.lineWidth = 15; k.lineCap = "butt";
    for (let j = 0; j < n - 1; j++) { const s = ((H[j] + H[j + 1]) / 2 - brut) / genlik; k.strokeStyle = s >= 0 ? karis([215, 226, 230], [194, 81, 12], s) : karis([215, 226, 230], [16, 90, 130], -s); k.beginPath(); k.moveTo(x(j) - 0.5, kot(j)); k.lineTo(x(j + 1) + 0.5, kot(j + 1)); k.stroke(); }
    k.setLineDash([5, 5]); k.lineWidth = 1; k.strokeStyle = "#8a9aa0"; k.beginPath(); k.moveTo(x0, y(brut)); k.lineTo(x1, y(brut)); k.stroke(); k.setLineDash([]);
    k.lineWidth = 2.5; k.strokeStyle = RENK.koyu; k.beginPath(); H.forEach((v, j) => j ? k.lineTo(x(j), y(v)) : k.moveTo(x(j), y(v))); k.stroke();
    const acik = kapanma > 0 ? Math.max(0, 1 - t / kapanma) : 0;
    k.fillStyle = "#fff"; k.strokeStyle = RENK.koyu; k.lineWidth = 2; k.fillRect(x1, kot(n - 1) - 22, 34, 32); k.strokeRect(x1, kot(n - 1) - 22, 34, 32); k.fillStyle = "#1a78a0"; k.fillRect(x1 + 4, kot(n - 1) + 6 - 24 * acik, 26, 24 * acik);
    yaz(k, "Göl", 12, y(brut) + 20, "left", true); yaz(k, `Vana %${sayi(100 * acik)} açık`, EN - 4, kot(n - 1) - 30, "right"); yaz(k, `Vana önü ${sayi(H.at(-1))} m su`, EN - 4, Math.max(14, Math.min(kot(n - 1) - 50, y(H.at(-1)) - 8)), "right", true);
  }), not("Turuncu: basınç durgun sudan yüksek. Koyu mavi: düşük. Siyah çizgi, suyun o noktada yükseleceği seviyedir. Dalga gölle vana arasında gidip geldikçe söner."));
}

function bacaCizimi(r, brut) {
  const T = r.saat_s, sure = T.at(-1), ust = r.ust_m, alt = Math.min(r.alt_m, -r.tunel_kaybi_m - 2), qm = Math.max(1e-6, ...r.tunel_debisi_m3s.map(Math.abs));
  return oynatici(900, 330, sure, [[sure / 25, "Yavaş"], [sure / 10, "Hızlı"], [1, "Gerçek hız"]], "Denge bacasında su seviyesi", (k, EN, BOY, t) => {
    const z = ara(T, r.seviye_m, t), q = ara(T, r.tunel_debisi_m3s, t), y = (v) => 24 + (ust - v) / (ust - alt) * 170, ty = 232, bx = 520, bw = Math.max(26, Math.min(90, 26 * r.baca_capi_m / r.tunel_capi_m));
    k.fillStyle = "#cfd8cf"; k.beginPath(); k.moveTo(150, y(0) - 8); k.lineTo(330, 60); k.lineTo(470, y(ust) - 6); k.lineTo(600, y(ust) - 6); k.lineTo(800, BOY - 40); k.lineTo(EN, BOY - 40); k.lineTo(EN, BOY); k.lineTo(0, BOY); k.lineTo(0, 270); k.lineTo(150, 270); k.fill();
    k.fillStyle = "#4b9dbd"; k.fillRect(0, y(0), 150, 270 - y(0)); k.fillRect(150, ty, bx - 150 + bw, 18);
    k.fillStyle = "#f7f9f9"; k.fillRect(bx, y(ust), bw, ty - y(ust)); k.fillStyle = "#4b9dbd"; k.fillRect(bx, Math.min(ty, y(z)), bw, ty + 1 - Math.min(ty, y(z)));
    k.strokeStyle = RENK.koyu; k.lineWidth = 2; k.beginPath(); k.moveTo(bx, y(ust)); k.lineTo(bx, ty); k.moveTo(bx + bw, y(ust)); k.lineTo(bx + bw, ty); k.stroke();
    k.strokeStyle = "#4b9dbd"; k.lineWidth = 12; k.beginPath(); k.moveTo(bx + bw - 2, ty + 9); k.lineTo(790, BOY - 46); k.stroke();
    k.fillStyle = "#fff"; k.strokeStyle = RENK.koyu; k.lineWidth = 2; k.fillRect(785, BOY - 72, 60, 34); k.strokeRect(785, BOY - 72, 60, 34);
    k.setLineDash([5, 5]); k.lineWidth = 1; k.strokeStyle = "#56666c"; k.beginPath(); k.moveTo(150, y(0)); k.lineTo(bx + bw + 30, y(0)); k.stroke(); k.setLineDash([]);
    for (let i = 0; i < 7; i++) {  // tünelde akış okları
      const L = 14 * q / qm, x = 185 + i * 48; if (Math.abs(L) < 1) continue; const s = Math.sign(L);
      k.strokeStyle = "#fff"; k.lineWidth = 2; k.beginPath(); k.moveTo(x - L, ty + 9); k.lineTo(x + L, ty + 9); k.moveTo(x + L - 5 * s, ty + 5); k.lineTo(x + L, ty + 9); k.lineTo(x + L - 5 * s, ty + 13); k.stroke();
    }
    yaz(k, "Göl", 12, y(0) + 20, "left", true); yaz(k, "Denge bacası", bx + bw + 10, y(ust) + 12, "left", true); yaz(k, `Seviye ${z >= 0 ? "+" : ""}${sayi(z, 1)} m`, bx + bw + 10, y(ust) + 30); yaz(k, `Tünel ${birimli(q, "m³/s", 1)}${q < -0.05 ? ", göle geri akıyor" : ""}`, 330, ty + 38, "center"); yaz(k, "Santral", 815, BOY - 50, "center");
  });
}

export async function dengeEkrani() {
  const t = tesis(), m = u.proje().santraller[u.secili()].santral.makine, a = (t.denge ??= {}), ust = baslik("suyolu", "Denge bacası");
  if (!m?.boru_capi_m || !m.boru_boyu_m) return [ust, kart(null, h("p", {}, "Uzun tünelli santralde türbin kapanınca tüneldeki su duramaz. Denge bacası, bu suyun yükselip yavaşlayabildiği dik kuyudur. Hesap için boru çapı ve boyu gerekir."), h("div", { class: "ust" }, h("button", { class: "ana", onclick: () => boruOner() }, "Uygun boruyu öner"), h("button", { onclick: () => u.git("suyolu") }, "Boru bilgilerini kendim gireceğim")))];
  const g = hesapGirdisi(); let r;
  try { r = await u.istek("denge", { ...g, denge: a }); } catch (e) { return [ust, h("p", { class: "bilgi hata" }, e.message), kart("Tünel ve baca", ...alanlar(a, m, null))]; }
  const b = r.darbe, kucuk = r.baca_kesiti_m2 < r.thoma_m2, gerek = b.bacasiz.hizlanma_s > 3 || b.bacasiz.yukselme_orani > 0.3, X = r.uclar;
  return [ust,
    h("p", { class: kucuk || (gerek && b.bacali.yukselme_orani > 0.3) ? "bilgi" : "bilgi iyi" }, h("b", {}, !gerek ? "Bu santralde denge bacası şart görünmüyor. " : "Denge bacası gerekli görünüyor. "), `Türbin kapanınca borudaki basınç bacasız %${sayi(100 * b.bacasiz.yukselme_orani)}, bacayla %${sayi(100 * b.bacali.yukselme_orani)} artar.`, kucuk ? ` Baca çok dar: su salınımı sönmez. Çapı en az ${sayi(r.onerilen_cap_m, 1)} m yapın.` : ""),
    kart(AD[r.olay], bacaCizimi(r, g.santral.net_dusu_m)),
    h("div", { class: "olculer" }, olcu("En yüksek seviye", "+" + sayi(Math.max(...Object.values(X).map((x) => x.en_yuksek_m)), 1), "m"), olcu("En düşük seviye", sayi(Math.min(...Object.values(X).map((x) => x.en_dusuk_m)), 1), "m"), olcu("Gereken baca yüksekliği", sayi(r.ust_m - r.alt_m, 1), "m"), olcu("Bir salınım", sayi(r.periyot_s / 60, 1), "dakika"), olcu("Sönme için en küçük çap", sayi(Math.sqrt(4 * r.thoma_m2 / Math.PI), 1), "m")),
    h("div", { class: "sol-form" }, kart("Tünel ve baca", ...alanlar(a, m, r)),
      h("div", {}, kart(null, egri({ baslik: "Bacadaki su seviyesi", birim: "m, göle göre", xBirim: "s", xBasamak: 0, basamak: 1, sifirdan: false, seriler: [{ ad: "Seviye", renk: RENK.mavi, noktalar: r.saat_s.map((x, i) => [x, r.seviye_m[i]]) }], yatay: [["göl", 0]], not: `Sürtünme olmasaydı tepe +${sayi(r.surtunmesiz_m, 1)} m olurdu.` })),
        kart("Bütün olaylar", h("div", { class: "tablo" }, h("table", {}, h("thead", {}, h("tr", {}, ["Olay", "En yüksek m", "En düşük m"].map((x) => h("th", {}, x)))), h("tbody", {}, OLAY.map(([k, ad]) => h("tr", {}, [ad, sayi(X[k].en_yuksek_m, 1), sayi(X[k].en_dusuk_m, 1)].map((x) => h("td", {}, x))))))), not("Gereken yükseklik, bu olayların uçlarına 2 m pay eklenerek bulunur. Art arda gelen olaylar ayrıca incelenmelidir."))))];
}
function alanlar(a, m, r) {
  const alan = (k, ek, v) => u.sayiAlani({ ...ek, deger: a[k] ?? v, yaz: (x) => { if (x === null) delete a[k]; else a[k] = x; setTimeout(u.ciz, 0); } });
  return [secim("Olay", a.olay ?? "kapanma", OLAY, (v) => { a.olay = v; }), alan("tunel_boyu_m", { ad: "Göl ile baca arası tünel", birim: "m", alt: 10, bos: true, ipucu: "Boşsa su yolunun %80'i alınır." }, r?.tunel_boyu_m ?? null), alan("tunel_capi_m", { ad: "Tünel çapı", birim: "m", alt: 0.2, ust: 25, bos: true }, r?.tunel_capi_m ?? null), alan("baca_capi_m", { ad: "Baca çapı", birim: "m", alt: 0.3, ust: 100, bos: true }, r?.baca_capi_m ?? null), alan("kapanma_s", { ad: "Türbinin kapanma ve açılma süresi", birim: "s", alt: 0.1, ust: 600 }, 6), alan("manning", { ad: "Tünel pürüzlülüğü (Manning)", birim: "", alt: 0.008, ust: 0.05 }, 0.014),
    not(`Bütün su yolu ${sayi(m.boru_boyu_m)} m. Baca, tünelin bitip dik borunun başladığı yere konur.`), h("button", { onclick: () => u.git("suyolu") }, "Boru ekranına git")];
}
