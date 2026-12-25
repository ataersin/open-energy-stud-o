// Santraller arasındaki su yolları. Tek kolda her santral bir öncekinin altındadır ve ulasim_saat alttakinde
// durur. Kollar birleşince her santralin kimlik'i, suyunu bırakanın bosaltim'ı olur. Ekran çizmez.
// Kurallar: docs/kararlar/0039-havza-agi.md
export const kollu = (p) => p.santraller.some((s) => "bosaltim" in s);
const yol = (x) => ({ ulasim_saat: x.ulasim_saat ?? 0, gecmis_birakilan_m3s: x.gecmis_birakilan_m3s ?? 0 });

// [{ust, alt, ulasim_saat, gecmis_birakilan_m3s}], ust ve alt santrallerin listedeki sırası
export function baglar(p) {
  if (!kollu(p)) return p.santraller.slice(1).map((s, i) => ({ ust: i, alt: i + 1, ...yol(s) }));
  return p.santraller.flatMap((s, i) => {
    const alt = s.bosaltim ? p.santraller.findIndex((x) => x.kimlik === s.bosaltim.hedef) : -1;
    return alt < 0 ? [] : [{ ust: i, alt, ...yol(s.bosaltim) }];
  });
}
export const bag = (p, ust) => baglar(p).find((b) => b.ust === ust) ?? null;
export const kollar = (p, i) => baglar(p).filter((b) => b.alt === i).map((b) => b.ust);
export function altindakiler(p, i) {  // suyun sırayla geçeceği santraller
  const l = [], b = baglar(p);
  for (let x = b.find((y) => y.ust === i); x && !l.includes(x.alt); x = b.find((y) => y.ust === l.at(-1))) l.push(x.alt);
  return l;
}
export const ustundekiler = (p, i) => p.santraller.map((_, j) => j).filter((j) => altindakiler(p, j).includes(i));

// Tek kolu kollu yazılışa çevirir. Modelin anlamı değişmez.
export function cevir(p) {
  if (kollu(p)) return;
  const b = baglar(p);
  p.santraller.forEach((s, i) => { s.kimlik = `s${i + 1}`; delete s.ulasim_saat; delete s.gecmis_birakilan_m3s; });
  p.santraller.forEach((s, i) => { const x = b.find((y) => y.ust === i); s.bosaltim = x ? { hedef: p.santraller[x.alt].kimlik, ...yol(x) } : null; });
}
export function yeniKimlik(p) { const var_ = new Set(p.santraller.map((s) => s.kimlik)); let n = p.santraller.length + 1; while (var_.has(`s${n}`)) n++; return `s${n}`; }
// Bağlantı kurulamıyorsa nedeni; kurulabiliyorsa null
export function engel(p, ust, alt) {
  const ad = (i) => p.santraller[i].ad;
  if (ust === alt) return `${ad(ust)} suyunu kendisine bırakamaz.`;
  if (altindakiler(p, alt).includes(ust)) return `${ad(alt)} zaten ${ad(ust)} santralinin üstünde. Bu bağlantıyla su kendi üstüne dönerdi.`;
  return null;
}
// Santral suyunu tek yere bırakır; yeni hedef eskisinin yerine geçer. Yalnız degistir() içinde çağrılır.
export function bagla(p, ust, alt, ek = {}) {
  const e = alt === null ? null : engel(p, ust, alt);
  if (e) throw new Error(e);
  const eski = bag(p, ust);
  cevir(p);
  p.santraller[ust].bosaltim = alt === null ? null : { hedef: p.santraller[alt].kimlik, ...yol({ ulasim_saat: p.adim_saat, ...eski, ...ek }) };
}
export function bagYaz(p, ust, alan, deger) {
  const b = bag(p, ust), kayit = kollu(p) ? p.santraller[ust].bosaltim : p.santraller[b.alt];
  kayit[alan] = deger;
  if (alan === "ulasim_saat" && Array.isArray(kayit.gecmis_birakilan_m3s)) kayit.gecmis_birakilan_m3s = kayit.gecmis_birakilan_m3s.at(-1) ?? 0;
}
// Silinen santralin üstündekiler suyunu onun altındakine bırakır; iki yolun süresi toplanır. Dönemden önce
// bırakılan debi üsttekinindir; adım adım verilmişse yeni süreye son değeriyle uzar.
export function sil(p, i) {
  const alt = bag(p, i), son = (x) => Array.isArray(x) ? x.at(-1) ?? 0 : x;
  const yeni = alt ? baglar(p).filter((b) => b.alt === i).map((b) => ({ ust: b.ust, ulasim_saat: b.ulasim_saat + alt.ulasim_saat, gecmis_birakilan_m3s: son(b.gecmis_birakilan_m3s) })) : [];
  if (kollu(p)) {
    for (const j of kollar(p, i)) p.santraller[j].bosaltim = null;
    for (const { ust, ...y } of yeni) p.santraller[ust].bosaltim = { hedef: p.santraller[alt.alt].kimlik, ...y };
  } else if (alt) {
    const s = p.santraller[alt.alt];
    if (yeni.length) Object.assign(s, { ulasim_saat: yeni[0].ulasim_saat, gecmis_birakilan_m3s: yeni[0].gecmis_birakilan_m3s });
    else { delete s.ulasim_saat; delete s.gecmis_birakilan_m3s; }
  }
  p.santraller.splice(i, 1); p.tesisler?.splice(i, 1);
}
// Çizimdeki yerler: su soldan sağa akar. Her kolun en üstü ayrı satırdadır, birleşen santral kolların ortasındadır.
export function yerlestir(p) {
  const n = p.santraller.length, uzak = (i) => altindakiler(p, i).length, en = Math.max(...p.santraller.map((_, i) => uzak(i))), yer = Array(n);
  let satir = 0;
  const dizilen = (i) => { const ust = kollar(p, i); const y = ust.length ? ust.map(dizilen).reduce((a, b) => a + b, 0) / ust.length : satir++; yer[i] = [en - uzak(i), y]; return y; };
  p.santraller.forEach((_, i) => { if (!bag(p, i)) dizilen(i); });
  return yer;
}
