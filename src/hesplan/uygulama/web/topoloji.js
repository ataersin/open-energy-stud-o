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
// Silinen santralin üstündekiler suyunu onun altındakine bırakır; iki yolun süresi toplanır
export function sil(p, i) {
  if (kollu(p)) {
    const alt = bag(p, i);
    for (const j of kollar(p, i)) { const b = p.santraller[j].bosaltim; p.santraller[j].bosaltim = alt ? { ...b, hedef: p.santraller[alt.alt].kimlik, ulasim_saat: b.ulasim_saat + alt.ulasim_saat, ...(Array.isArray(b.gecmis_birakilan_m3s) ? { gecmis_birakilan_m3s: b.gecmis_birakilan_m3s.at(-1) ?? 0 } : {}) } : null; }
  }
  p.santraller.splice(i, 1); p.tesisler?.splice(i, 1);
  if (!i && !kollu(p) && p.santraller[0]) for (const k of ["ulasim_saat", "gecmis_birakilan_m3s"]) delete p.santraller[0][k];
}
// Çizimdeki yerler: su soldan sağa akar. Her kolun en üstü ayrı satırdadır, birleşen santral kolların ortasındadır.
export function yerlestir(p) {
  const n = p.santraller.length, uzak = (i) => altindakiler(p, i).length, en = Math.max(...p.santraller.map((_, i) => uzak(i))), yer = Array(n);
  let satir = 0;
  const dizilen = (i) => { const ust = kollar(p, i); const y = ust.length ? ust.map(dizilen).reduce((a, b) => a + b, 0) / ust.length : satir++; yer[i] = [en - uzak(i), y]; return y; };
  p.santraller.forEach((_, i) => { if (!bag(p, i)) dizilen(i); });
  return yer;
}
