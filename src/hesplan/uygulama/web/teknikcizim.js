// Ölçülü teknik çizimler: su yolu boy kesiti, gövde en kesiti ve türbin kesitleri. Kurallar: docs/kararlar/0068-teknik-cizimler.md
import { h, s, sayi } from "./grafik.js";

let no = 0;
const RENK = { cizgi: "#1b232c", ince: "#55616e", su: "#1c6ca8", enerji: "#b4500b", metal: "#c9d1d6" };
const yaz = (x, y, metin, sinif = "", hiza = "start", aci = 0) => s("text", { x, y, class: sinif, "text-anchor": hiza, ...(aci ? { transform: `rotate(${aci} ${x} ${y})` } : {}) }, metin);
const cizgi = (d, sinif, ek = {}) => s("path", { d, class: sinif, ...ek });
const kotYaz = (z, b) => Math.abs(z) < 0.05 ? "±0,0" : `${z > 0 ? "+" : "−"}${sayi(Math.abs(z), b)}`;

// Zemin, beton, dolgu ve su dolguları; kesilen metal ayrıca taranır
function desenler(k) {
  const d = (ad, en, zemin, ...ic) => s("pattern", { id: `${ad}-${k}`, width: en, height: en, patternUnits: "userSpaceOnUse" }, s("rect", { width: en, height: en, fill: zemin }), ...ic), c = (yol, renk, kalin = 1) => s("path", { d: yol, stroke: renk, "stroke-width": kalin, fill: "none" });
  return s("defs", {}, d("zemin", 12, "#e9e4d8", c("M0 12L12 0M-3 3L3 -3M9 15L15 9", "#b7ab91", 0.9)), d("beton", 22, "#e6e8e8", c("M4 5l3 1-2 2zM14 13l4-1-1 4zM16 3h1M6 16h1M11 9h1M19 20h1", "#8f999d", 0.9)),
    d("dolgu", 14, "#e6d9bb", s("circle", { cx: 4, cy: 4, r: 1.3, fill: "#ab9666" }), s("circle", { cx: 11, cy: 10, r: 1.6, fill: "none", stroke: "#ab9666" })), d("cekirdek", 8, "#c2a273", c("M0 8L8 0", "#8a6c3f", 0.9)), d("su", 16, "#cfe6f2", c("M1 5h7M9 12h6", "#7fb2cf", 0.9)),
    d("metal", 6, "#d5dbdf", c("M0 6L6 0M-1.5 1.5L1.5 -1.5M4.5 7.5L7.5 4.5", "#5d6a73", 0.8)),
    s("linearGradient", { id: `mil-${k}`, x1: 0, x2: 1, y1: 0, y2: 0 }, ...[[0, "#7e8b93"], [0.35, "#f1f4f6"], [1, "#6d7a82"]].map(([o, r]) => s("stop", { offset: o, "stop-color": r }))),
    s("linearGradient", { id: `cark-${k}`, x1: 0, x2: 1, y1: 0, y2: 0 }, ...[[0, "#8d5a34"], [0.4, "#e7b48d"], [1, "#96603a"]].map(([o, r]) => s("stop", { offset: o, "stop-color": r }))));
}
// Ölçü çizgisi: uçlarda ok, yazı çizginin üstünde. Ok sığmıyorsa dışarıdan içeri bakar
function olcu(x1, y1, x2, y2, metin, { yan = 0, sinif = "" } = {}) {
  const L = Math.hypot(x2 - x1, y2 - y1), ux = (x2 - x1) / (L || 1), uy = (y2 - y1) / (L || 1), dar = L < 24, dikey = Math.abs(uy) > 0.7, ok = (x, y, yon) => { const a = 7 * yon, b = 2.4; return `M${x} ${y}L${x + ux * a - uy * b} ${y + uy * a + ux * b}L${x + ux * a + uy * b} ${y + uy * a - ux * b}Z`; }, y = dar ? -1 : 1, tas = dar ? 14 : 0;
  const mx = (x1 + x2) / 2, my = (y1 + y2) / 2;
  return s("g", { class: `olculu ${sinif}` }, cizgi(`M${x1 - ux * tas} ${y1 - uy * tas}L${x2 + ux * tas} ${y2 + uy * tas}`, "ince"), s("path", { d: ok(x1, y1, y) + ok(x2, y2, -y), class: "ok" }),
    dikey ? (dar || yan) ? yaz(mx + (yan || 1) * 9, my + 4, metin, "", (yan || 1) > 0 ? "start" : "end") : yaz(mx - 5, my, metin, "", "middle", -90) : yaz(mx, my - 5, metin, "", "middle"));
}
const seviye = (x, y, metin, hiza = "start") => s("g", { class: "seviye" }, s("path", { d: `M${x} ${y}l-6 -9h12Z` }), cizgi(`M${x - 9} ${y + 3}h18M${x - 5} ${y + 6}h10`, "ince"), yaz(hiza === "start" ? x + 10 : x - 10, y - 4, metin, "", hiza));
// Parçadan dışarı çıkan ince çizgiyle adı
const ad = (x, y, x2, y2, metin, hiza = "start") => s("g", { class: "parca" }, cizgi(`M${x} ${y}L${x2} ${y2}h${hiza === "start" ? 6 : -6}`, "ince"), s("circle", { cx: x, cy: y, r: 2 }), yaz(x2 + (hiza === "start" ? 9 : -9), y2 + 4, metin, "", hiza));
const antet = (EN, BOY, baslik, olcek) => s("g", { class: "antet" }, cizgi(`M12 ${BOY - 34}H${EN - 12}M${EN - 292} ${BOY - 34}V${BOY - 12}`, "ince"), yaz(22, BOY - 18, baslik, "kalin"), yaz(EN - 282, BOY - 18, olcek), s("rect", { x: 12, y: 12, width: EN - 24, height: BOY - 24, class: "cerceve" }));
const pafta = (EN, BOY, etiket, k, ...ic) => h("div", { class: "kesit-kap teknik" }, s("svg", { viewBox: `0 0 ${EN} ${BOY}`, role: "img", "aria-label": etiket }, desenler(k), ...ic.flat(Infinity).filter(Boolean)));
// 1, 2 veya 5'in katı olan ölçek çubuğu
function cubuk(x, y, pxM) {
  const ham = 110 / pxM, u = 10 ** Math.floor(Math.log10(ham)), m = [5, 2, 1].map((c) => c * u).find((v) => v <= ham), p = m * pxM;
  return s("g", { class: "olculu" }, s("rect", { x, y, width: p / 2, height: 5, fill: RENK.cizgi }), s("rect", { x: x + p / 2, y, width: p / 2, height: 5, fill: "#fff", stroke: RENK.cizgi }), yaz(x, y - 4, "0", "", "middle"), yaz(x + p, y - 4, `${sayi(m, m < 1 ? 1 : 0)} m`, "", "middle"));
}

// d: kesitVerisi() + {surtunme_m, yerel_m, hiz_m_s, tunel_boyu_m, tunel_capi_m, tunel_kaybi_m, adet, dere_kotu_m}. Bütün kotlar dere yatağından
export function yolKesiti(d) {
  const EN = 1000, BOY = 470, k = ++no, H = d.yukseklik_m, ek = Math.max(0, d.ek_dusu_m ?? 0), kuyruk = d.seviye_m - d.dusu_m, D = d.boru_capi_m, tunel = d.tunel_boyu_m ?? 0;
  const ust = H + Math.max(1, d.tepe_payi_m ?? 0.05 * H), alt = Math.min(kuyruk, -ek), ara = ust - alt, dag = tunel ? 0.22 * ara : 0, py = 285 / (ara + dag), y = (z) => 62 + (ust + dag - z) * py;
  const agiz = Math.min(d.seviye_m - 0.5, Math.max(D / 2, (d.en_az_m ?? 0.6 * H) - Math.max(D, 0.12 * H))), santral = alt - Math.min(D, 0.05 * ara);
  const x0 = 250, x1 = 800, boy = d.boru_boyu_m + tunel, beton = d.tip === "beton", tepeX = beton ? [x0, x0 + 12] : [x0 - 7, x0 + 7], zt = tunel ? agiz - 0.04 * (agiz - santral) : null, etekZ = Math.min(agiz, Math.max(santral, D));
  // Yatay ölçek p (piksel/m) seçilince eksenin yeri. Boru ile tünelin yatay uzunluğu ayrı ayrı kendi boyundan ve kot farkından bulunur
  const yerlestir = (p) => {
    const taban = Math.max(34, Math.min(150, (beton ? 0.8 : 3.5) * H * p)), sag = x0 + (beton ? taban : taban / 2), sol = beton ? x0 : x0 - taban / 2, xa = beton ? x0 : sol + (tepeX[0] - sol) * agiz / ust;
    const xt = tunel ? x1 - Math.sqrt(Math.max(0, d.boru_boyu_m ** 2 - (zt - santral) ** 2)) * p : null;
    return { sag, sol, xt, eksen: tunel ? [[xa, agiz], [xt, zt], [x1, santral]] : agiz > etekZ ? [[xa, agiz], [sag, etekZ], [x1, santral]] : [[xa, agiz], [x1, santral]] };
  };
  const uzun = ([xa, za], [xb, zb], p) => Math.hypot((xb - xa) / p, zb - za);
  // Boy, iki ucun kot farkından kısaysa yol ölçülü çizilemez
  const olculu = tunel ? d.boru_boyu_m > zt - santral && tunel > agiz - zt : boy > agiz - santral;
  let px = (x1 - x0) / (0.2 * boy);
  if (olculu) {
    let az = 1e-7, cok = 1e5;  // p büyüdükçe çizilen yol kısalır; istenen boyu veren p ikiye bölerek aranır
    for (let i = 0; i < 90; i++) {
      const p = Math.sqrt(az * cok), { eksen: e, xt } = yerlestir(p);
      if (tunel ? xt > e[0][0] && uzun(e[0], e[1], p) > tunel : e.slice(1).reduce((t, n, j) => t + uzun(e[j], n, p), 0) > boy) az = p; else cok = p;
    }
    px = az;
  }
  const yerler = yerlestir(px), { sag, sol } = yerler;
  if (tunel && !olculu) { yerler.xt = x0 + (x1 - x0) * tunel / boy; yerler.eksen[1][0] = yerler.xt; }
  const { xt, eksen } = yerler;
  const yol = (l) => l.map(([x, z], i) => `${i ? "L" : "M"}${x} ${y(z)}`).join(""), kalin = Math.max(5, Math.min(13, D * py));
  // Zemin: tünelde dağ borunun üstündedir, açık boruda boru zemine oturur
  const yer = tunel ? [[sag, 0], [sag + 40, ust + 0.3 * dag], [(sag + xt) / 2, ust + 0.8 * dag], [xt, zt + 0.05 * ara], [x1 - 34, alt + 0.02 * ara]] : [[sag, 0], [x1 - 34, alt + 0.02 * ara]];
  const zeminYol = `M12 ${y(0.22 * H)} Q90 ${y(0.05 * H)} 170 ${y(0)} H${sag}${yer.slice(1).map(([x, z]) => `L${x} ${y(z)}`).join("")} V${y(alt) + 14} H${EN - 12}`;
  const kayip = (d.surtunme_m ?? 0) + (d.yerel_m ?? 0) + (d.tunel_kaybi_m ?? 0), hizYuku = (d.hiz_m_s ?? 0) ** 2 / 19.62, tunelYuku = (d.tunel_hiz_m_s ?? 0) ** 2 / 19.62, e0 = d.seviye_m - (d.yerel_m ?? 0), e1 = d.seviye_m - kayip, et = e0 - (d.tunel_kaybi_m ?? 0), enerji = tunel ? [[x0, e0], [xt, et], [x1, e1]] : [[x0, e0], [x1, e1]];
  const kot = (z) => d.dere_kotu_m != null ? `${sayi(d.dere_kotu_m + z, 1)} m` : `${kotYaz(z, 1)} m`, yp = y(santral), boru = [cizgi(yol(eksen), "", { stroke: RENK.cizgi, "stroke-width": kalin + 3, fill: "none", "stroke-linejoin": "round" }), cizgi(yol(eksen), "", { stroke: "#dbeaf3", "stroke-width": kalin, fill: "none", "stroke-linejoin": "round" })], orta = tunel ? [(xt + x1) / 2, (zt + santral) / 2] : [(x0 + x1) / 2 + 40, (eksen.at(-2)[1] + santral) / 2], oranKat = py / px;
  return pafta(EN, BOY, "Su yolunun ölçülü boy kesiti", k, 
    s("path", { d: `M12 ${y(d.seviye_m)}H${x0}V${y(0)}H170Q90 ${y(0.05 * H)} 12 ${y(0.22 * H)}Z`, fill: `url(#su-${k})` }), s("path", { d: `M${x1 + 40} ${y(kuyruk)}H${EN - 12}V${y(alt) + 16}H${x1 + 40}Z`, fill: `url(#su-${k})` }),
    s("path", { d: `${zeminYol}V${BOY - 34}H12Z`, fill: `url(#zemin-${k})` }), cizgi(zeminYol, "kalin"),
    !beton && boru,  // dolgu gövdenin yanından geçen boru gövdenin arkasında kalır
    s("path", { d: `M${sol} ${y(0) + 5}L${tepeX[0]} ${y(ust)}H${tepeX[1]}L${sag} ${y(0) + 5}Z`, fill: `url(#${beton ? "beton" : "dolgu"}-${k})`, class: "kalin" }),
    beton && boru, cizgi(yol(eksen), "eksen"),
    tunel && ad((x0 + xt) / 2, y((agiz + zt) / 2), (x0 + xt) / 2 + 20, y((agiz + zt) / 2) + 34, `Tünel ${sayi(tunel)} m, Ø ${sayi(d.tunel_capi_m, 1)} m${d.tunel_hiz_m_s ? `, V = ${sayi(d.tunel_hiz_m_s, 1)} m/s` : ""}`),
    // Santral
    s("path", { d: `M${x1 - 20} ${yp + 16}V${y(alt) - 34}H${x1 + 44}V${yp + 16}Z`, fill: `url(#beton-${k})`, class: "kalin" }), s("rect", { x: x1 - 12, y: y(alt) - 27, width: 48, height: 20, fill: "#fff", stroke: RENK.ince }), s("circle", { cx: x1 + 6, cy: yp, r: 8, fill: "#fff", stroke: RENK.cizgi, "stroke-width": 1.6 }), cizgi(`M${x1 + 6} ${yp - 8}V${y(alt) - 16}M${x1 - 2} ${yp}h16`, "kalin"), s("rect", { x: x1 - 3, y: y(alt) - 22, width: 18, height: 10, fill: RENK.metal, stroke: RENK.cizgi }),
    yaz(x1 + 22, y(alt) - 41, d.mw < 1 ? `${sayi(1000 * d.mw)} kW` : `${sayi(d.mw, d.mw < 10 ? 1 : 0)} MW`, "kalin", "middle"),
    // Seviyeler ve enerji çizgisi
    cizgi(`M12 ${y(d.seviye_m)}H${x0}`, "su"), cizgi(`M${x0} ${y(d.seviye_m)}H935`, "kesik"), Math.abs(y(H) - y(d.seviye_m)) > 14 && [cizgi(`M12 ${y(H)}H${x0}`, "kesik"), seviye(212, y(H), `Dolu göl ${kot(H)}`, "end")], d.en_az_m != null && y(d.en_az_m) - y(d.seviye_m) > 14 && [cizgi(`M12 ${y(d.en_az_m)}H${x0}`, "kesik"), seviye(212, y(d.en_az_m), `En az ${kot(d.en_az_m)}`, "end")],
    seviye(150, y(d.seviye_m), `Göl ${kot(d.seviye_m)}`, "end"), seviye(EN - 40, y(kuyruk), "", "end"), yaz(EN - 22, y(alt) + 34, `Kuyruk suyu ${kot(kuyruk)}`, "zeminde", "end"),
    kayip > 0 && [cizgi(`M${x0} ${y(d.seviye_m)}L${yol(enerji).slice(1)}`, "enerji"), // Hız her kesitte farklıdır: tünelden boruya geçişte basınç çizgisi basamak yapar
      cizgi(yol(tunel ? [[x0, e0 - tunelYuku], [xt, et - tunelYuku], [xt, et - hizYuku], [x1, e1 - hizYuku]] : enerji.map(([x, z]) => [x, z - hizYuku])), "basinc")],
    // Ölçüler
    olcu(x1 + 72, y(e1), x1 + 72, y(kuyruk), `Net düşü ${sayi(e1 - kuyruk, 1)} m`), cizgi(`M${x1} ${y(e1)}H${x1 + 78}`, "ince"), olcu(x1 + 112, y(d.seviye_m), x1 + 112, y(kuyruk), `Brüt düşü ${sayi(d.dusu_m, 1)} m`),
    kayip > 0 && yaz(x1 - 14, y(d.seviye_m) - 6, `Kayıp ${sayi(kayip, 2)} m`, "turuncu", "end"),
    ust * py > 30 && [olcu(sag + 16, y(ust), sag + 16, y(0), `${sayi(ust, 1)} m`, { yan: 1 }), cizgi(`M${tepeX[1]} ${y(ust)}H${sag + 22}`, "ince")],
    ad(orta[0], y(orta[1]), orta[0] + (tunel ? -26 : 20), y(orta[1]) + (tunel ? 40 : -34), `${d.adet > 1 ? `${sayi(d.adet)} boru, ` : ""}L = ${sayi(d.boru_boyu_m)} m, Ø ${sayi(D, 2)} m${d.hiz_m_s ? `, V = ${sayi(d.hiz_m_s, 1)} m/s` : ""}`, tunel ? "end" : "start"),
    // Gösterim
    s("g", { transform: `translate(${EN - 330} 30)` }, cizgi("M0 0h26", "enerji"), yaz(32, 4, "Enerji çizgisi"), cizgi("M150 0h26", "basinc"), yaz(182, 4, "Basınç çizgisi")), olculu && cubuk(32, BOY - 48, px),
    antet(EN, BOY, "Su yolu boy kesiti", olculu ? `Düşey ölçek yatayın ${sayi(oranKat, oranKat < 10 ? 1 : 0)} katı. Ön tasarım` : "Yatay ölçek temsili"),
    !olculu && yaz(EN / 2, BOY - 46, "Yazılan boru veya tünel boyu iki ucun kot farkından kısa. Yatay uzunluklar temsilidir.", "turuncu", "middle"));
}

// Gövdenin en kesiti; yatay ve düşey ölçek aynıdır. r: "govde" isteğinin sonucu
export function govdeKesiti(r) {
  const EN = 1000, BOY = 450, k = ++no, H = r.toplam_m, beton = r.tip === "beton", su = r.yukseklik_m, p = Math.min(270 / H, 560 / r.taban_m), yt = 350, y = (z) => yt - z * p;
  const x0 = Math.max(250, (EN - r.taban_m * p) / 2), a = beton ? x0 : x0 + r.memba_egimi * H * p, b = a + r.tepe_m * p, c = x0 + r.taban_m * p, xs = beton ? x0 : x0 + r.memba_egimi * su * p, m = (a + b) / 2;
  const govde = beton ? `M${x0} ${yt}V${y(H)}H${b}L${b} ${y(Math.max(0, H - Math.min(H, r.tepe_m * H / Math.max(r.taban_m, r.tepe_m + 0.01))))}L${c} ${yt}Z` : `M${x0} ${yt}L${a} ${y(H)}H${b}L${c} ${yt}Z`;
  return pafta(EN, BOY, `${beton ? "Beton" : "Dolgu"} gövdenin ölçülü en kesiti`, k,
    s("path", { d: `M12 ${y(su)}H${xs}L${x0} ${yt}H12Z`, fill: `url(#su-${k})` }), s("path", { d: `M12 ${yt}H${EN - 12}V${BOY - 34}H12Z`, fill: `url(#zemin-${k})` }), cizgi(`M12 ${yt}H${EN - 12}`, "kalin"),
    s("path", { d: beton ? `M${x0 - 1} ${yt}V${y(H)}H${b}L${c} ${yt}Z` : govde, fill: `url(#${beton ? "beton" : "dolgu"}-${k})`, class: "kalin" }),
    !beton && s("path", { d: `M${m - 0.2 * H * p} ${yt + 12}L${m - 3} ${y(0.96 * H)}H${m + 3}L${m + 0.2 * H * p} ${yt + 12}Z`, fill: `url(#cekirdek-${k})`, class: "ince" }),
    !beton && ad(m + 0.08 * H * p, y(0.35 * H), m + 0.08 * H * p + 50, y(0.35 * H) - 6, "Kil çekirdek (temsili)"),
    cizgi(`M12 ${y(su)}H${xs}`, "su"), seviye(100, y(su), "Dolu göl"),
    olcu(x0, yt + 30, c, yt + 30, `Taban ${sayi(r.taban_m, 1)} m`), cizgi(`M${x0} ${yt}v36M${c} ${yt}v36`, "ince"), olcu(a, y(H) - 16, b, y(H) - 16, `Tepe ${sayi(r.tepe_m, 1)} m`), cizgi(`M${a} ${y(H)}v-22M${b} ${y(H)}v-22`, "ince"),
    olcu(c + 70, y(H), c + 70, yt, `Yükseklik ${sayi(H, 1)} m`), cizgi(`M${b} ${y(H)}H${c + 76}`, "ince"), olcu(56, y(su), 56, yt, `Su ${sayi(su, 1)} m`), beton ? [olcu(x0 - 24, y(H), x0 - 24, y(su), `Tepe payı ${sayi(H - su, 1)} m`, { yan: -1 }), cizgi(`M${a} ${y(H)}H${x0 - 30}`, "ince")] : [olcu(b + 70, y(H), b + 70, y(su), `Tepe payı ${sayi(H - su, 1)} m`, { yan: 1 }), cizgi(`M${xs} ${y(su)}H${b + 78}`, "kesik")],
    !beton && [yaz((x0 + a) / 2 - 12, y(H / 2) - 8, `1 : ${sayi(r.memba_egimi, 2)}`, "kalin", "end"), yaz((b + c) / 2 + 14, y(H / 2) - 8, `1 : ${sayi(r.mansap_egimi, 2)}`, "kalin")], beton && yaz((b + c) / 2 + 16, y(H / 2) - 8, `1 : ${sayi((r.taban_m - r.tepe_m) / H, 2)}`, "kalin"),
    yaz(30, yt - 10, "Memba"), yaz(EN - 30, yt - 10, "Mansap", "", "end"), cubuk(40, BOY - 48, p), antet(EN, BOY, `${beton ? "Beton ağırlık" : "Dolgu"} gövde en kesiti`, "Yatay ve düşey ölçek aynı. Ön tasarım"));
}

// ---- Türbin kesitleri: çark çapı ölçülüdür, öbür oranlar temsilidir ----
const jenerator = (x, y, k) => [s("rect", { x: x - 62, y: y - 40, width: 124, height: 40, rx: 3, fill: `url(#metal-${k})`, class: "kalin" }), s("rect", { x: x - 34, y: y - 36, width: 68, height: 32, fill: `url(#mil-${k})`, class: "ince" }), s("rect", { x: x - 72, y, width: 144, height: 6, fill: RENK.metal, class: "ince" }), s("rect", { x: x - 16, y: y - 50, width: 32, height: 10, fill: RENK.metal, class: "ince" })];
const tiKesit = (x, y, k, yon, R) => s("g", {}, s("circle", { cx: x, cy: y, r: R + 5, fill: `url(#metal-${k})`, class: "kalin" }), s("circle", { cx: x, cy: y, r: R, fill: `url(#su-${k})`, class: "ince" }), s("circle", { cx: x, cy: y, r: 3, fill: RENK.su }), yon > 0 ? s("circle", { cx: x, cy: y, r: 8, fill: "none", stroke: RENK.su }) : cizgi(`M${x - 6} ${y - 6}l12 12M${x + 6} ${y - 6}l-12 12`, "su"));
function tepkiKesiti(r, k) {  // Francis, Kaplan, pervane: düşey eksenli ünite
  const X = 470, Y = 250, R = 78, francis = r.tip === "francis", iki = (f) => [-1, 1].flatMap((y) => f(y)), salR = [40, 31], salX = R + 96, L = [];
  // Beton kütle ve emme borusu
  L.push(s("path", { d: `M190 ${Y - 78}H750V470H190Z`, fill: `url(#beton-${k})`, class: "ince" }), s("path", { d: `M${X - R - 16} ${Y - 78}H${X + R + 16}V${Y - 34}H${X - R - 16}Z`, fill: "#fff", class: "ince" }));
  L.push(s("path", { d: `M${X - R * 0.92} ${Y + 34}L${X - R * 1.12} ${Y + 128}Q${X - R * 1.1} 452 ${X + 40} 452H750V392H${X + R * 1.5}Q${X + R * 1.14} 388 ${X + R * 1.1} ${Y + 118}L${X + R * 0.92} ${Y + 34}Z`, fill: `url(#su-${k})`, class: "kalin" }), cizgi(`M${X + 10} ${Y + 60}V${Y + 120}Q${X + 14} 424 ${X + 90} 424H735l-9 -4m9 4l-9 4`, "akim"));
  // Salyangoz kesitleri ve sabit kanatlar
  L.push(...iki((i) => { const q = salR[i > 0 ? 0 : 1], x = X + i * (salX + (i > 0 ? 8 : 0)); return [s("path", { d: `M${X + i * (R + 8)} ${Y - 17}H${x - i * q * 0.7}V${Y + 17}H${X + i * (R + 8)}Z`, fill: `url(#su-${k})`, class: "ince" }), tiKesit(x, Y, k, i, q), s("rect", { x: X + i * (R + 44) - 5, y: Y - 17, width: 10, height: 34, fill: `url(#metal-${k})`, class: "ince" }), s("rect", { x: X + i * (R + 20) - 6, y: Y - 17, width: 12, height: 34, fill: "#8fa3ad", class: "kalin" }), cizgi(`M${X + i * (R + 20)} ${Y - 17}V${Y - 52}h${-i * 12}`, "kalin")]; }));
  // Türbin kapağı, yatak ve mil
  L.push(...iki((i) => [s("path", { d: `M${X + i * 15} ${Y - 46}H${X + i * (R + 30)}V${Y - 17}H${X + i * (R - 4)}L${X + i * 24} ${Y - 26}H${X + i * 15}Z`, fill: `url(#metal-${k})`, class: "kalin" })]), s("rect", { x: X - 24, y: Y - 66, width: 48, height: 20, fill: `url(#metal-${k})`, class: "ince" }), s("rect", { x: X - 12, y: 92, width: 24, height: Y - 92 - 20, fill: `url(#mil-${k})`, class: "kalin" }), s("rect", { x: X - 22, y: 142, width: 44, height: 9, fill: RENK.metal, class: "kalin" }), ...jenerator(X, 96, k));
  if (francis) L.push(...iki((i) => [s("path", { d: `M${X + i * R} ${Y - 17}Q${X + i * R * 0.5} ${Y - 10} ${X + i * R * 0.3} ${Y + 26}Q${X + i * R * 0.55} ${Y + 40} ${X + i * R * 0.9} ${Y + 34}Q${X + i * R * 0.84} ${Y + 20} ${X + i * R} ${Y + 17}Z`, fill: `url(#cark-${k})`, class: "kalin" }), ...[0.25, 0.5, 0.75].map((t) => cizgi(`M${X + i * R} ${Y - 17 + 34 * t}Q${X + i * R * (0.52 + 0.3 * t)} ${Y - 8 + 26 * t} ${X + i * R * (0.32 + 0.56 * t)} ${Y + 27 + 9 * t}`, "ince"))]), s("path", { d: `M${X - R} ${Y - 25}H${X + R}V${Y - 17}Q${X + R * 0.42} ${Y - 10} ${X + R * 0.26} ${Y + 28}L${X} ${Y + 48}L${X - R * 0.26} ${Y + 28}Q${X - R * 0.42} ${Y - 10} ${X - R} ${Y - 17}Z`, fill: `url(#mil-${k})`, class: "kalin" }), ...iki((i) => [s("path", { d: `M${X + i * R} ${Y + 17}q${-i * R * 0.12} 4 ${-i * R * 0.09} 19h${i * 7}q0 -10 ${i * 9} -13Z`, fill: `url(#metal-${k})`, class: "kalin" })]));
  else L.push(...iki((i) => [s("path", { d: `M${X + i * (R + 14)} ${Y + 17}Q${X + i * R * 0.95} ${Y + 20} ${X + i * R * 0.95} ${Y + 40}V${Y + 78}`, class: "kalin", fill: "none" }), s("path", { d: `M${X + i * R * 0.36} ${Y + 30}Q${X + i * R * 0.7} ${Y + 20} ${X + i * R * 0.92} ${Y + 34}V${Y + 52}Q${X + i * R * 0.66} ${Y + 60} ${X + i * R * 0.36} ${Y + 48}Z`, fill: `url(#cark-${k})`, class: "kalin" }), r.tip === "kaplan" && s("circle", { cx: X + i * R * 0.3, cy: Y + 39, r: 7, fill: "#fff", class: "kalin" })]), s("path", { d: `M${X - 15} ${Y - 22}H${X + 15}L${X + R * 0.38} ${Y + 14}V${Y + 58}Q${X + R * 0.3} ${Y + 88} ${X} ${Y + 104}Q${X - R * 0.3} ${Y + 88} ${X - R * 0.38} ${Y + 58}V${Y + 14}Z`, fill: `url(#mil-${k})`, class: "kalin" }));
  L.push(cizgi(`M${X} 30V462`, "eksen"));
  L.push(ad(X + 40, 78, 800, 62, "Jeneratör"), ad(X + 8, 170, 800, 128, "Mil"), ad(X + 60, Y - 34, 800, 168, "Türbin kapağı"), ad(X + R + 20, Y - 6, 800, 208, "Ayar kanadı"), ad(X + R + 44, Y + 8, 800, 248, "Sabit kanat"), ad(X + salX + 24, Y + 14, 800, 288, "Salyangoz"), ad(X + R * 0.7, Y + (francis ? 26 : 42), 800, 328, francis ? "Francis çarkı" : r.tip === "kaplan" ? "Kaplan çarkı, döner kanat" : "Pervane çarkı, sabit kanat"), ad(700, 410, 800, 398, "Emme borusu"));
  const yc = Y + (francis ? 17 : 40), cx = X - R * (francis ? 1 : 0.95), cs = X + R * (francis ? 1 : 0.95);
  L.push(olcu(cx, 474, cs, 474, `Çark çapı ${sayi(r.cap_m, 2)} m`), cizgi(`M${cx} ${yc}V480M${cs} ${yc}V480`, "kesik"));
  if (r.kurulum_m != null) { const z = Y + (r.kurulum_m >= 0 ? 1 : -1) * Math.min(120, Math.max(16, 200 / 10 * Math.abs(r.kurulum_m))); L.push(cizgi(`M90 ${Y}H${X - R - 60}`, "kesik"), cizgi(`M60 ${z}H188`, "su"), seviye(118, z, "Kuyruk suyu", "end"), olcu(160, Y, 160, z, `${r.kurulum_m >= 0 ? "en çok" : "en az"} ${sayi(Math.abs(r.kurulum_m), 1)} m`, { yan: 1 }), yaz(62, r.kurulum_m >= 0 ? Y - 8 : Y + 18, "Çark ekseni")); }
  return L;
}
function peltonKesiti(r, k) {
  const X = 430, Y = 262, R = 104, jet = Math.max(1, Math.min(6, r.jet ?? 2)), n = 20, L = [];
  L.push(s("path", { d: `M${X - 176} ${Y + 150}V${Y - 60}Q${X - 170} ${Y - 168} ${X} ${Y - 168}T${X + 176} ${Y - 60}V${Y + 150}Z`, fill: "#f4f6f7", class: "kalin" }), s("path", { d: `M${X - 200} ${Y + 150}H${X + 200}V470H${X - 200}Z`, fill: `url(#beton-${k})`, class: "ince" }), s("path", { d: `M${X - 130} ${Y + 150}H${X + 130}V445H${X - 130}Z`, fill: "#fff", class: "ince" }), s("path", { d: `M${X - 130} 420H${X + 130}V445H${X - 130}Z`, fill: `url(#su-${k})` }), cizgi(`M${X - 130} 420H${X + 130}`, "su"), seviye(X + 90, 420, "Kuyruk suyu", "end"));
  for (let j = 0; j < Math.min(2, jet); j++) L.push(s("g", { transform: `rotate(${j * 48} ${X} ${Y})` }, s("path", { d: `M${X - 330} ${Y + R - 26}H${X - 196}L${X - 142} ${Y + R - 8}V${Y + R + 8}L${X - 196} ${Y + R + 26}H${X - 330}Z`, fill: `url(#su-${k})`, class: "kalin" }), s("path", { d: `M${X - 300} ${Y + R - 4}H${X - 190}Q${X - 166} ${Y + R - 13} ${X - 134} ${Y + R}Q${X - 166} ${Y + R + 13} ${X - 190} ${Y + R + 4}H${X - 300}Z`, fill: `url(#metal-${k})`, class: "ince" }), s("path", { d: `M${X - 142} ${Y + R - 6}H${X - 6}V${Y + R + 6}H${X - 142}Z`, fill: "#5aa5cc" }), s("path", { d: `M${X - 128} ${Y + R + 34}L${X - 116} ${Y + R + 10}H${X - 98}L${X - 108} ${Y + R + 34}Z`, fill: RENK.metal, class: "kalin" })));
  for (let i = 0; i < n; i++) L.push(s("g", { transform: `rotate(${i * 360 / n} ${X} ${Y})` }, s("path", { d: `M${X - 7} ${Y + R - 22}Q${X - 17} ${Y + R - 6} ${X - 9} ${Y + R + 17}Q${X + 3} ${Y + R + 13} ${X + 7} ${Y + R - 22}Z`, fill: `url(#cark-${k})`, class: "ince" })));
  L.push(s("circle", { cx: X, cy: Y, r: R - 20, fill: `url(#metal-${k})`, class: "kalin" }), s("circle", { cx: X, cy: Y, r: R - 32, fill: "#eef1f3", class: "ince" }), ...Array.from({ length: 8 }, (_, i) => s("circle", { cx: X + 44 * Math.cos(i * Math.PI / 4), cy: Y + 44 * Math.sin(i * Math.PI / 4), r: 5, fill: "#fff", class: "ince" })), s("circle", { cx: X, cy: Y, r: 20, fill: `url(#mil-${k})`, class: "kalin" }), cizgi(`M${X - 190} ${Y}H${X + 190}M${X} ${Y - 182}V${Y + 146}`, "eksen"), s("circle", { cx: X, cy: Y, r: R, class: "eksen" }));
  L.push(ad(X + 60, Y - 146, 700, 100, "Gövde muhafazası"), ad(X + 86, Y - 66, 700, 150, "Kepçeler"), ad(X + 12, Y - 8, 700, 200, "Mil"), ad(X + 60, Y + 36, 700, 246, "Çark diski"), ad(X - 40, Y + R + 2, 700, 372, "Su huzmesi"), ad(X - 112, Y + R + 24, 700, 412, "Saptırıcı"), ad(X - 226, Y + R, 160, 440, "Meme ve iğne", "end"));
  L.push(olcu(X + 210, Y - R, X + 210, Y + R, `Çark çapı ${sayi(r.cap_m, 2)} m`), cizgi(`M${X} ${Y - R}H${X + 216}M${X} ${Y + R}H${X + 216}`, "kesik"));
  if (jet > 2) L.push(yaz(700, 300, `${sayi(jet)} memeden ikisi çizildi`));
  return L;
}
function caprazKesiti(r, k) {
  const X = 450, Y = 250, R = 92, n = 28, L = [];
  L.push(s("path", { d: `M${X - 210} ${Y + 110}H${X + 210}V470H${X - 210}Z`, fill: `url(#beton-${k})`, class: "ince" }), s("path", { d: `M${X - 130} ${Y + 110}H${X + 130}V445H${X - 130}Z`, fill: "#fff", class: "ince" }), s("path", { d: `M${X - 130} 415H${X + 130}V445H${X - 130}Z`, fill: `url(#su-${k})` }), cizgi(`M${X - 130} 415H${X + 130}`, "su"));
  L.push(s("path", { d: `M${X - 150} ${Y + 110}V${Y - 40}L${X - 60} ${Y - 132}H${X + 60}Q${X + 150} ${Y - 110} ${X + 150} ${Y}V${Y + 110}Z`, fill: "#f4f6f7", class: "kalin" }), s("path", { d: `M${X - 330} ${Y - 176}L${X - 160} ${Y - 176}Q${X - 10} ${Y - 176} ${X + 30} ${Y - R - 4}A${R + 4} ${R + 4} 0 0 0 ${X - R + 2} ${Y - 26}Q${X - 150} ${Y - 92} ${X - 330} ${Y - 92}Z`, fill: `url(#su-${k})`, class: "kalin" }), s("path", { d: `M${X - 150} ${Y - 132}Q${X - 90} ${Y - 150} ${X - 44} ${Y - 92}Q${X - 92} ${Y - 112} ${X - 150} ${Y - 132}Z`, fill: `url(#metal-${k})`, class: "kalin" }));
  for (let i = 0; i < n; i++) L.push(s("g", { transform: `rotate(${i * 360 / n} ${X} ${Y})` }, s("path", { d: `M${X} ${Y - R}Q${X + 13} ${Y - R + 12} ${X + 7} ${Y - R * 0.68}`, stroke: "#96603a", "stroke-width": 4, fill: "none" })));
  L.push(s("circle", { cx: X, cy: Y, r: R, class: "kalin", fill: "none" }), s("circle", { cx: X, cy: Y, r: R * 0.67, class: "ince", fill: "none" }), s("circle", { cx: X, cy: Y, r: 14, fill: `url(#mil-${k})`, class: "kalin" }), cizgi(`M${X - 74} ${Y - 76}L${X + 26} ${Y + 58}L${X + 48} ${Y + 150}l-7 -8m7 8l3 -10`, "akim"), cizgi(`M${X - 170} ${Y}H${X + 170}M${X} ${Y - 190}V${Y + 130}`, "eksen"));
  L.push(ad(X - 220, Y - 134, 700, 62, "Boru ağzı"), ad(X - 80, Y - 122, 700, 106, "Ayar kanadı"), ad(X + 74, Y - 48, 700, 170, "Çark kanatları"), ad(X + 8, Y + 6, 700, 230, "Mil"), ad(X + 34, Y + 92, 700, 330, "Su çarkı iki kez geçer"), olcu(X - 190, Y - R, X - 190, Y + R, `Çark çapı ${sayi(r.cap_m, 2)} m`), cizgi(`M${X} ${Y - R}H${X - 196}M${X} ${Y + R}H${X - 196}`, "kesik"));
  return L;
}
const TIP = { francis: "Francis", kaplan: "Kaplan", uskur: "Pervane", pelton: "Pelton", capraz: "Çapraz akışlı" };
// r: {tip, cap_m, devir_dk, kurulum_m, jet}
export function turbinKesiti(r) {
  const k = ++no, ciz = { pelton: peltonKesiti, capraz: caprazKesiti }[r.tip] ?? tepkiKesiti;
  return pafta(1000, 530, `${TIP[r.tip]} türbinin ölçülü kesiti`, k, ciz(r, k), antet(1000, 530, `${TIP[r.tip]} türbin kesiti, ${sayi(r.devir_dk)} devir/dk`, "Çark çapı ölçülü, öbür oranlar temsili"));
}
