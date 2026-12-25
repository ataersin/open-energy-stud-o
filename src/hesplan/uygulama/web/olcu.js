// Gösterim birimleri. Hesap ve proje her zaman m³/s, hm³, MW ve TL ile çalışır; yalnız ekrandaki sayı çevrilir.
// Kurallar: docs/kararlar/0050-birim-ve-dil.md
import { sayi } from "./grafik.js";

let tercih = () => null, kur = () => 1;
export const bagla = (oku, kurOku) => { tercih = oku; kur = kurOku; };
const usd = () => 1 / Math.max(1e-9, kur());
// tercih adı ve değeri -> { ana birim: [yeni birim, çarpan, eklenen basamak] }
const CEVRIM = {
  debi: { ls: { "m³/s": ["L/s", () => 1000, -3] } },
  hacim: { binm3: { "hm³": ["bin m³", () => 1000, -3] } },
  guc: { kw: { MW: ["kW", () => 1000, -3] } },
  para: { usd: { TL: ["USD", usd, 0], "TL/MWh": ["USD/MWh", usd, 2], "bin TL": ["bin USD", usd, 1], "milyon TL": ["milyon USD", usd, 2], "mn TL": ["mn USD", usd, 2] } },
};
const TERS = Object.fromEntries(Object.entries(CEVRIM).flatMap(([k, secenek]) => Object.values(secenek).flatMap((s) => Object.keys(s).map((b) => [b, k]))));
const bul = (birim) => { const k = TERS[birim]; return k ? CEVRIM[k][tercih(k)]?.[birim] : null; };

// Birimin ekranda yazılan adı ve ana birimden çarpanı
export const birimi = (birim) => bul(birim)?.[0] ?? birim;
export const carpani = (birim) => bul(birim)?.[1]() ?? 1;
export const basamagi = (birim, b) => b < 0 ? b : Math.min(4, Math.max(0, b + (bul(birim)?.[2] ?? 0)));
// Ana birimdeki değerin yalnız sayısı, [sayı, birim] ikilisi ve "sayı birim" metni
export const olcuDeger = (x, birim, b = 0) => sayi(x * carpani(birim), basamagi(birim, b));
export const birimIkili = (x, birim, b = 0) => [olcuDeger(x, birim, b), birimi(birim)];
export const birimli = (x, birim, b = 0) => birimIkili(x, birim, b).join(" ");
// Sonu birimle biten başlık: "Göl hm³", "NPV, milyon TL", "Güç (MW)"
const ADLAR = Object.keys(TERS).sort((a, b) => b.length - a.length);
export function basligi(metin) {
  const b = ADLAR.find((a) => metin.endsWith(a) && /(^|[\s(])$/.test(metin.slice(0, -a.length))), p = !b && ADLAR.find((a) => metin.endsWith(`(${a})`));
  return b ? metin.slice(0, -b.length) + birimi(b) : p ? `${metin.slice(0, -p.length - 2)}(${birimi(p)})` : metin;
}
// Grafik serileri: aynı kural, verinin tamamına. xAlan: x ekseninin birimi de çevrilebilir.
const kat = (veri, c) => c === 1 ? veri : Array.from(veri, (x) => x === null ? null : x * c);
export const seriCevir = (d) => { const c = carpani(d.birim); return c === 1 ? { ...d, birim: birimi(d.birim) } : { ...d, birim: birimi(d.birim), veri: kat(d.veri, c) }; };
export function grafikCevir(g) {
  const c = carpani(g.birim), cx = carpani(g.xBirim), b = birimi(g.birim), bx = birimi(g.xBirim);
  if (b === g.birim && bx === g.xBirim) return g;
  const nokta = (n) => [n[0] * cx, n[1] * c], cift = (l, k) => l?.map(([ad, v, ...ek]) => [ad, v * k, ...ek]);
  return { ...g, birim: b, xBirim: bx, ...(g.basamak == null ? {} : { basamak: basamagi(g.birim, g.basamak) }), ...(g.xBasamak == null ? {} : { xBasamak: basamagi(g.xBirim, g.xBasamak) }),
    ...(g.seriler ? { seriler: g.seriler.map((d) => ({ ...d, ...(d.veri ? { veri: kat(d.veri, c) } : {}), ...(d.noktalar ? { noktalar: d.noktalar.map(nokta) } : {}) })) } : {}),
    ...(g.bant ? { bant: { ...g.bant, alt: kat(g.bant.alt, c), ust: kat(g.bant.ust, c) } } : {}), ...(g.sinirlar ? { sinirlar: cift(g.sinirlar, c) } : {}), ...(g.cizgi ? { cizgi: [g.cizgi[0], g.cizgi[1] * c] } : {}),
    ...(g.yatay ? { yatay: cift(g.yatay, c) } : {}), ...(g.dikey ? { dikey: cift(g.dikey, cx) } : {}), ...(g.isaret ? { isaret: g.isaret.map(([ad, x, y, r]) => [ad, x * cx, y * c, r]) } : {}),
    ...(g.satirlar && !g.hucreler ? { satirlar: cift(g.satirlar, c) } : {}), ...(g.noktalar ? { noktalar: g.noktalar.map((n) => n.map((x) => x * c)) } : {}) };
}
