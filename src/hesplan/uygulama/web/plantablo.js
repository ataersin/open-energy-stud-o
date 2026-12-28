// Plan sonucunun tabloları: saat × gün çalışma tablosu, gün gün özet, bir günün saatleri. Bütün sayılar planın adımlarından
// toplanır; tablolar yeniden hesap yapmaz. Kurallar: docs/kararlar/0064-sonuc-tablosu-hiz-ptf-ekrani.md
// plan: { saat (adım, saat), ilk_hacim, adlar (ünite adları ya da null), kota (hm³ -> m), adimlar: [{ zaman, ptf, gelen_m3s, turbin_m3s,
//   savak_m3s, can_m3s (ayrı yoldan can suyu), mw, gelir_tl (gider düşülmüş), gider_tl, acilis, hacim_hm3, uniteler_mw?, uniteler_m3s?, calisan? }], kunye, dosya (Excel için) }
import { debiYaz } from "./ekranlar.js";
import { h, sayi } from "./grafik.js";
import { excele } from "./grafikarac.js";
import { basligi, birimi, birimli, olcuDeger } from "./olcu.js";

const KISA = ["Paz", "Pzt", "Sal", "Çar", "Per", "Cum", "Cmt"], HM3 = 0.0036;  // 1 m³/s, 1 saatte 0,0036 hm³
export const SAATLER = Array.from({ length: 24 }, (_, i) => `${String(i).padStart(2, "0")}:00`);
export const gunBasligi = (t) => `${KISA[new Date(t + "T00:00Z").getUTCDay()]} ${t.slice(8)}.${t.slice(5, 7)}`;
let u, olcut = "mw";
export const bagla = (uygulama) => { u = uygulama; };

// ---- Toplama ----
export function topla(l, saat, oncekiHacim) {
  const top = (f) => l.reduce((a, x) => a + f(x), 0), mwh = top((x) => x.mw) * saat, gelir = top((x) => x.gelir_tl), gider = top((x) => x.gider_tl ?? 0), son = l.at(-1);
  return { zaman: l[0].zaman, sure_saat: l.length * saat, ptf: top((x) => x.ptf) / l.length, gelen_m3s: top((x) => x.gelen_m3s) / l.length, turbin_m3s: top((x) => x.turbin_m3s) / l.length, savak_m3s: top((x) => x.savak_m3s) / l.length, can_m3s: top((x) => x.can_m3s) / l.length,
    gelen_hm3: top((x) => x.gelen_m3s) * saat * HM3, su_hm3: top((x) => x.turbin_m3s) * saat * HM3, savak_hm3: top((x) => x.savak_m3s) * saat * HM3, can_hm3: top((x) => x.can_m3s) * saat * HM3,
    mwh, mw: mwh / (l.length * saat), gelir_tl: gelir, gider_tl: gider, brut_tl: gelir + gider, satis_ptf: mwh > 0 ? (gelir + gider) / mwh : null,
    calisma_saat: l.filter((x) => x.turbin_m3s > 1e-9).length * saat, acilis: top((x) => x.acilis ?? 0), hacim_hm3: son.hacim_hm3, hacim_farki: son.hacim_hm3 - oncekiHacim,
    uniteler_mw: son.uniteler_mw?.map((_, k) => top((x) => x.uniteler_mw[k]) / l.length), uniteler_m3s: son.uniteler_m3s?.map((_, k) => top((x) => x.uniteler_m3s[k]) / l.length), calisan: l[0].calisan == null ? null : Math.max(...l.map((x) => x.calisan)) };
}
const saatYaz = (dk) => dk % 60 ? `${String(Math.floor(dk / 60)).padStart(2, "0")}:${String(dk % 60).padStart(2, "0")}` : String(dk / 60).padStart(2, "0");
const dakika = (z) => 60 * z.slice(11, 13) + +z.slice(14, 16);
// Santralin çalıştığı aralıklar, günün dakikası olarak: [[baş, son], ...]
export function araliklar(l, saat) {
  const c = [];
  for (const x of l) if (x.turbin_m3s > 1e-9) { const b = dakika(x.zaman), s = b + Math.round(60 * saat); if (c.length && c.at(-1)[1] === b) c.at(-1)[1] = s; else c.push([b, s]); }
  return c;
}
export const araliklarYaz = (l) => l.length ? l.map(([b, s]) => `${saatYaz(b)}-${saatYaz(s)}`).join(", ") : "çalışmaz";
export function hazirla(plan) {
  const { adimlar, saat } = plan, grupla = (n) => { const m = new Map(); let once = plan.ilk_hacim; for (const x of adimlar) { const k = x.zaman.slice(0, n); if (!m.has(k)) m.set(k, []); m.get(k).push(x); } return [...m].map(([k, l]) => { const t = { anahtar: k, adimlar: l, ...topla(l, saat, once) }; once = t.hacim_hm3; return t; }); };
  const gunler = grupla(10).map((x) => ({ ...x, tarih: x.anahtar, araliklar: araliklar(x.adimlar, saat) }));
  return { ...plan, gunler, saatler: new Map(grupla(13).map((x) => [x.anahtar, x])), toplam: topla(adimlar, saat, plan.ilk_hacim) };
}

// Ana çizimdeki değerler çalışma tablosunun saatlik toplamasından gelir; göl kotu adım sonuna aittir.
export function planGrafikVerisi(p) {
  const saatler = [...p.saatler.values()];
  return { zaman: saatler.map((x) => x.zaman.slice(8, 10) + "." + x.zaman.slice(5, 7) + " " + x.zaman.slice(11, 16)),
    ptf: saatler.map((x) => x.ptf), guc: saatler.map((x) => x.mw), gol: saatler.map((x) => p.kota(x.hacim_hm3)) };
}

// ---- Saat × gün ----
// Excel gibi: üstte günler, solda saatler. hucre(gün, saat): {deger, alt, stil, baslik, sinif}; dipler: [[ad, [gün başına yazı]], ...]
// sade: sıralama ve dışa aktarma düğmesi konmaz. ek: {baslik, deger(saat)} sağdaki toplam sütunu; sec(gün, saat): güne veya hücreye basınca
export function gunSaat(id, gunler, hucre, dipler, { ek, sec, secili, sade = false } = {}) {
  const td = (c, d, s) => h("td", { style: c.stil, title: c.baslik, class: [c.sinif, sec && "sec"].filter(Boolean).join(" ") || null, onclick: sec && (() => sec(d, s)) }, c.deger, c.alt != null && h("small", {}, c.alt));
  const bas = (t, d) => h("th", { scope: "col" }, sec ? h("button", { type: "button", "aria-pressed": String(d === secili), title: "Bu günün ayrıntısı", onclick: () => sec(d) }, gunBasligi(t)) : gunBasligi(t));
  // Başlığı gün seçen tabloya sıralama düğmesi konmaz
  return h("div", { class: "tablo hafta-tablo", id, tabindex: 0, role: "region", "aria-label": "Saat ve gün tablosu; yatay kaydırılabilir" }, h("table", { "data-donandi": sec || sade ? "1" : null }, h("thead", {}, h("tr", {}, h("th", { scope: "col" }, "Saat"), gunler.map(bas), ek && h("th", { scope: "col", class: "toplam" }, ek.baslik))),
    h("tbody", {}, SAATLER.map((s, i) => h("tr", {}, h("th", { scope: "row" }, s), gunler.map((_, g) => td(hucre(g, i), g, i)), ek && h("td", { class: "toplam" }, ek.deger(i))))),
    h("tfoot", {}, dipler.map(([ad, l]) => h("tr", {}, h("th", { scope: "row" }, ad), l.map((x, i) => h("td", { class: ek && i === gunler.length ? "toplam" : null }, x)))))));
}
const fiyatYaz = (x) => x == null ? "" : olcuDeger(x, "TL/MWh"), suYaz = (x) => olcuDeger(x, "hm³", 3), paraYaz = (x) => olcuDeger(x, "TL"), sureYaz = (x) => sayi(x, Number.isInteger(+x.toFixed(6)) ? 0 : 2);
// ad, birim, hücre, duran saatte de yazılır mı, sağdaki sütunun başlığı ve değeri
const OLCUT = {
  mw: ["Güç", "MW", (x) => olcuDeger(x.mw, "MW", 1), false, "Toplam MWh", (l) => sayi(l.reduce((a, x) => a + x.mwh, 0), 1)],
  debi: ["Türbin debisi", "m³/s", (x) => debiYaz(x.turbin_m3s), false, "Toplam hm³", (l) => suYaz(l.reduce((a, x) => a + x.su_hm3, 0))],
  su: ["Kullanılan su", "hm³", (x) => suYaz(x.su_hm3), false, "Toplam hm³", (l) => suYaz(l.reduce((a, x) => a + x.su_hm3, 0))],
  gelir: ["Gelir", "TL", (x) => paraYaz(x.gelir_tl), false, "Toplam TL", (l) => paraYaz(l.reduce((a, x) => a + x.gelir_tl, 0))],
  ptf: ["PTF", "TL/MWh", (x) => fiyatYaz(x.ptf), true, "Ortalama", (l) => fiyatYaz(l.reduce((a, x) => a + x.ptf, 0) / l.length)],
  gelen: ["Gelen su", "m³/s", (x) => debiYaz(x.gelen_m3s), true, "Toplam hm³", (l) => suYaz(l.reduce((a, x) => a + x.gelen_hm3, 0))],
  gol: ["Göldeki su", "hm³", (x) => olcuDeger(x.hacim_hm3, "hm³", 2), true, "Son gün", (l) => olcuDeger(l.at(-1).hacim_hm3, "hm³", 2)],
};
export function calismaTablosu(p, id, { sec, secili } = {}) {
  const kap = h("div", { class: "calisma" }), { gunler: G, toplam: T } = p, tarih = G.map((g) => g.tarih), enCok = Math.max(1e-9, ...[...p.saatler.values()].map((x) => x.mw)), hepsi = [...G, T];
  const al = (d, s) => p.saatler.get(`${tarih[d]}T${SAATLER[s].slice(0, 2)}`), satir = (ad, birim, f) => [birim ? `${ad}, ${birimi(birim)}` : ad, hepsi.map(f)];
  const ciz = () => {
    const [ad, birim, yaz, hep, ekBaslik, ekDeger] = OLCUT[olcut];
    const hucre = (d, s) => {
      const x = al(d, s);
      if (!x) return { deger: "–", sinif: "durur", baslik: "Planın dışında" };
      const durur = !(x.calisma_saat > 0), yazilir = hep || (olcut === "gelir" && Math.abs(x.gelir_tl) > 0.005),  // duran saatte de durdurma gideri olabilir
        kisa = !durur && x.calisma_saat < 1 - 1e-9;  // saatin bir bölümü: ünite sonradan açılmıştır veya plan saatin ortasında başlar
      return { deger: durur && !yazilir ? "·" : yaz(x), alt: kisa ? `${sayi(60 * x.calisma_saat)} dk` : null, sinif: durur ? "durur" : null, stil: durur ? null : `background:rgba(26,120,160,${(0.12 + 0.43 * Math.max(0, x.mw / enCok)).toFixed(2)})`,
        baslik: `${gunBasligi(tarih[d])} ${SAATLER[s]}: ${x.sure_saat < 1 - 1e-9 ? `plan ${x.zaman.slice(11, 16)}-${bitis(x)} arasını kapsar, ortalama bu süreyedir; ` : ""}PTF ${birimli(x.ptf, "TL/MWh")}, ` + (durur ? "çalışmıyor" + (Math.abs(x.gelir_tl) > 0.005 ? `, ${birimli(x.gelir_tl, "TL")}` : "") : `${debiYaz(x.turbin_m3s)} ${birimi("m³/s")}, ${sayi(x.mwh, 2)} MWh, ${birimli(x.gelir_tl, "TL")}`) };
    };
    const ek = G.length > 1 && { baslik: basligi(ekBaslik), deger: (s) => { const l = tarih.map((_, d) => al(d, s)).filter(Boolean); return l.length ? ekDeger(l) : "–"; } };
    const dip = [satir("Çalışma, saat", "", (x) => sureYaz(x.calisma_saat)), satir("Kullanılan su", "hm³", (x) => suYaz(x.su_hm3)), satir("Üretim, MWh", "", (x) => sayi(x.mwh, 1)), satir("Gelir", "TL", (x) => paraYaz(x.gelir_tl)), satir("Satış fiyatı", "TL/MWh", (x) => fiyatYaz(x.satis_ptf)), satir("Ortalama PTF", "TL/MWh", (x) => fiyatYaz(x.ptf)), satir("Gün sonu göl", "hm³", (x) => olcuDeger(x.hacim_hm3, "hm³", 2))];
    kap.replaceChildren(h("div", { class: "ust hafta-ayar" }, h("div", { class: "secmeli", role: "group", "aria-label": "Tabloda ne görünsün?" }, Object.entries(OLCUT).map(([k, [m]]) => h("button", { type: "button", "aria-pressed": String(k === olcut), onclick: () => { olcut = k; ciz(); } }, m))), excelDugmesi(p)),
      gunSaat(id, tarih, hucre, G.length > 1 ? dip : dip.map(([a, l]) => [a, l.slice(0, 1)]), { ek, sec, secili }),
      h("p", { class: "not" }, `${ad}, ${birimi(birim)}. Renkli saatte santral çalışır; renk koyulaştıkça yük artar. ${hep ? "Duran saatler renksizdir." : "Nokta, santralin durduğu saattir."}`));
  };
  ciz();
  return kap;
}

// ---- Gün gün özet ----
const farkYaz = (x) => (x > 5e-4 ? "+" : "") + suYaz(x);
const sutunlar = (l) => l.filter(Boolean);
export function gunOzeti(p, id, { sec, secili } = {}) {
  const gider = p.toplam.gider_tl > 0.5, S = sutunlar([["Çalışma saatleri", (x) => (x.araliklar ? araliklarYaz(x.araliklar) : "").split(", ").flatMap((y, i) => [i ? ", " : "", h("span", {}, y)])], ["Süre saat", (x) => sureYaz(x.calisma_saat)], ["Ünite açılışı", (x) => sayi(x.acilis)], ["Gelen su hm³", (x) => suYaz(x.gelen_hm3)], ["Kullanılan su hm³", (x) => suYaz(x.su_hm3)],
    ["Savak hm³", (x) => suYaz(x.savak_hm3)], ["Ayrı bırakılan can suyu hm³", (x) => suYaz(x.can_hm3)], ["Göl değişimi hm³", (x) => farkYaz(x.hacim_farki)], ["Gün sonu göl hm³", (x) => olcuDeger(x.hacim_hm3, "hm³", 2)], ["Üretim MWh", (x) => sayi(x.mwh, 1)], ["Satış fiyatı TL/MWh", (x) => fiyatYaz(x.satis_ptf)],
    gider && ["Satış geliri TL", (x) => paraYaz(x.brut_tl)], gider && ["Açma kapama gideri TL", (x) => paraYaz(x.gider_tl)], [gider ? "Net gelir TL" : "Gelir TL", (x) => paraYaz(x.gelir_tl)]]);
  const satir = (x, ad) => [h("td", {}, ad), S.map(([, f]) => h("td", {}, f(x)))];
  return h("div", { class: "tablo gun-ozeti", id }, h("table", {}, h("thead", {}, h("tr", {}, h("th", {}, "Gün"), S.map(([ad]) => h("th", {}, basligi(ad))))),
    h("tbody", {}, p.gunler.map((x, i) => h("tr", { class: i === secili ? "secili" : null }, satir(x, sec ? h("button", { type: "button", title: "Bu günün ayrıntısı", onclick: () => sec(i) }, gunBasligi(x.tarih)) : gunBasligi(x.tarih))))),
    h("tfoot", {}, h("tr", {}, satir(p.toplam, "Toplam")))));
}

// ---- Bir günün satırları ----
// satirlar: saatler veya adımlar (topla çıktısı). sec(sıra): satıra basınca
// Türbinden geçmeyen su adım tablosunda yalnız varsa, Excel'de her zaman yazılır (hepsi)
const adimSutunlari = (p, gider, adim, hepsi) => sutunlar([p.saat < 1 && !adim && ["Çalışma dakika", (x) => 60 * x.calisma_saat, (v) => v ? sayi(v) : ""], ["PTF TL/MWh", (x) => x.ptf, (v) => fiyatYaz(v)], ["Gelen su m³/s", (x) => x.gelen_m3s, debiYaz], ["Türbin debisi m³/s", (x) => x.turbin_m3s, debiYaz], (hepsi || p.toplam.savak_hm3 > 1e-6) && ["Savak m³/s", (x) => x.savak_m3s, debiYaz], (hepsi || p.toplam.can_hm3 > 1e-6) && ["Ayrı bırakılan can suyu m³/s", (x) => x.can_m3s, debiYaz],
  ...(adim && p.adimlar[0].uniteler_m3s ? p.adlar : []).map((ad, k) => [`${ad} m³/s`, (x) => x.uniteler_m3s[k], debiYaz]), ...(p.adlar ?? []).map((ad, k) => [`${ad} MW`, (x) => x.uniteler_mw[k], (v) => olcuDeger(v, "MW", 2)]), !p.adlar && p.adimlar[0].calisan != null && ["Çalışan ünite", (x) => x.calisan, (v) => sayi(v)],
  ["Güç MW", (x) => x.mw, (v) => olcuDeger(v, "MW", 2), "mw"], ["Üretim MWh", (x) => x.mwh, (v) => sayi(v, 2), "mwh"], ["Kullanılan su hm³", (x) => x.su_hm3, suYaz], gider && ["Satış geliri TL", (x) => x.brut_tl, paraYaz], gider && ["Açma kapama gideri TL", (x) => x.gider_tl, paraYaz],
  [gider ? "Net gelir TL" : "Gelir TL", (x) => x.gelir_tl, paraYaz], ["Göl hm³", (x) => x.hacim_hm3, (v) => olcuDeger(v, "hm³", 3)], p.kota && ["Göl seviyesi m", (x) => p.kota(x.hacim_hm3), (v) => sayi(v, 2)]]);
const bitis = (x) => { const t = dakika(x.zaman) + Math.round(60 * x.sure_saat); return `${String(Math.floor(t / 60)).padStart(2, "0")}:${String(t % 60).padStart(2, "0")}`; };
export function gunTablosu(p, d, id, { sec, secili, adim } = {}) {
  const g = p.gunler[d], l = adim ? adimTopla(p, g) : SAATLER.map((s) => p.saatler.get(`${g.tarih}T${s.slice(0, 2)}`)).filter(Boolean), S = adimSutunlari(p, g.gider_tl > 0.5, adim);
  const degisti = (i) => { const y = p.gunler[d - 1]?.adimlar.at(-1), once = i ? l[i - 1] : y; return adim && once && l[i].uniteler_m3s?.some((q, k) => (q > 0) !== (once.uniteler_m3s[k] > 0)); };  // ünite açıldı veya durdu
  const dip = (ad) => /^(Üretim|Kullanılan|Satış geliri|Açma|Net|Gelir)/.test(ad), satirlar = l.map((x, i) => h("tr", { "data-sira": i, class: [(i === secili || degisti(i)) && "secili", !(x.calisma_saat > 0) && "durur"].filter(Boolean).join(" ") || null, onclick: sec && (() => sec(i)) },
    h("td", {}, sec ? h("button", { type: "button", "aria-label": `${x.zaman.slice(11, 16)} saatini seç` }, `${x.zaman.slice(11, 16)}-${bitis(x)}`) : `${x.zaman.slice(11, 16)}-${bitis(x)}`), S.map(([, al, yaz, k]) => h("td", { "data-k": k }, yaz(al(x))))));
  return h("div", { class: "tablo gun-tablosu" + (adim ? " uzun" : ""), id }, h("table", {}, h("thead", {}, h("tr", {}, h("th", {}, "Saat"), S.map(([ad]) => h("th", {}, basligi(ad))))), h("tbody", {}, satirlar),
    h("tfoot", {}, h("tr", {}, h("td", {}, "Gün toplamı"), S.map(([ad, al, yaz]) => h("td", {}, dip(ad) ? yaz(al(g)) : ""))))));
}
const adimTopla = (p, g) => { let once = p.ilk_hacim; return g.adimlar.map((x) => { const t = topla([x], p.saat, once); once = x.hacim_hm3; return t; }); };

// ---- Excel: ana birimlerle; künyesinde planın kimliği vardır ----
export const excelDugmesi = (p) => h("button", { type: "button", onclick: u.dene(() => yazdir(p)) }, "Excel dosyası");
async function yazdir(p) {
  const y = (x, b = 3) => x == null ? "" : +x.toFixed(b), S = adimSutunlari(p, p.toplam.gider_tl > 0.5, true, true);
  const olc = (alan) => p.gunler.map((g) => g.tarih).map((t) => (s) => y(p.saatler.get(`${t}T${s.slice(0, 2)}`)?.[alan]));
  const matris = (ad, alan) => ({ ad, parcalar: [{ tur: "tablo", baslik: ["Saat", ...p.gunler.map((g) => gunBasligi(g.tarih))], satirlar: SAATLER.map((s) => [s, ...olc(alan).map((f) => f(s))]) }] });
  const ozet = (ad, x) => [ad, x.araliklar ? araliklarYaz(x.araliklar) : "", y(x.calisma_saat), x.acilis, y(x.gelen_hm3, 4), y(x.su_hm3, 4), y(x.savak_hm3, 4), y(x.can_hm3, 4), y(x.hacim_farki, 4), y(x.hacim_hm3, 4), y(x.mwh), y(x.satis_ptf, 2), y(x.brut_tl, 2), y(x.gider_tl, 2), y(x.gelir_tl, 2)];
  await excele("Üretim planı", null, [
    { ad: "Gün gün", parcalar: [{ tur: "tablo", baslik: ["Gün", "Çalışma saatleri", "Süre saat", "Ünite açılışı", "Gelen su hm³", "Kullanılan su hm³", "Savak hm³", "Ayrı bırakılan can suyu hm³", "Göl değişimi hm³", "Gün sonu göl hm³", "Üretim MWh", "Satış fiyatı TL/MWh", "Satış geliri TL", "Açma kapama gideri TL", "Net gelir TL"], satirlar: [...p.gunler.map((g) => ozet(gunBasligi(g.tarih), g)), ozet("Toplam", p.toplam)] }] },
    matris("Güç MW", "mw"), matris("PTF TL MWh", "ptf"),
    { ad: "Adım adım", parcalar: [{ tur: "tablo", baslik: ["Gün", "Başlangıç", "Bitiş", ...S.map(([ad]) => ad)], satirlar: p.gunler.flatMap((g) => adimTopla(p, g).map((x) => [gunBasligi(g.tarih), x.zaman.slice(11, 16), bitis(x), ...S.map(([, al]) => y(al(x), 4))])) }] },
  ], { dosya: p.dosya, kunye: p.kunye });
}
