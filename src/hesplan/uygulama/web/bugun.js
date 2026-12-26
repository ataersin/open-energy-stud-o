// Bugün: işletmecinin gün başında bakacağı tek sayfa. Yalnız okur; plan yapmaz, santrale komut göndermez.
import { baslik, kart, not, olcu, seviye } from "./ekranlar.js";
import { h, sayi } from "./grafik.js";
import { bitenHaftalar } from "./haftakarne.js";
import { basligi, birimIkili, olcuDeger } from "./olcu.js";
import { gunEkle, tarihYaz } from "./ptf.js";
import { gopDurumu, gunBul, trSaati } from "./ptfgun.js";

let u;
export const bagla = (uygulama) => { u = uygulama; };
const iki = (x) => String(x).padStart(2, "0"), topla = (d) => d.reduce((a, b) => a + b, 0);

// Günün planı: onaylanan günlük plan, yoksa saklanan haftalık planların en yenisi
export function gunPlani(i, gun) {
  const p = u.proje(), ad = p.santraller[i].ad, g = p.tesisler?.[i]?.isletme?.gunluk?.find((x) => x.tarih === gun && x.plan_mw);
  if (g) return { kaynak: "onaylanan günlük plan", mw: g.plan_mw, fiyat: g.plan_fiyat, hacim: g.son_hacim_hm3, sira: null };
  const hafta = (p.haftalar ?? []).filter((x) => x.ad === ad && x.kayit.guc_mw).map((x) => ({ ...x, sira: Math.round((Date.parse(gun) - Date.parse(x.kayit.bas.slice(0, 10))) / 864e5) })).filter((x) => x.sira >= 0 && x.sira < 7).toSorted((a, b) => a.yapildi < b.yapildi ? 1 : -1)[0];
  if (!hafta) return null;
  const k = hafta.kayit, n = 60 / k.adim_dk, bas = 24 * n * hafta.sira, saatlik = (d) => Array.from({ length: 24 }, (_, s) => topla(d.slice(bas + n * s, bas + n * s + n)) / n);
  return { kaynak: `${tarihYaz(k.bas)} haftasının planı`, mw: saatlik(k.guc_mw), adimlar: k.guc_mw.slice(bas, bas + 24 * n), fiyat: saatlik(k.fiyat_tl_mwh), hacim: k.hacim_hm3[bas + 24 * n - 1], sira: hafta.sira };
}
// mw: günün eşit adımları; 24 veya 48 değer. Aralıklar planın kendi adımıyla yazılır
export function araliklar(mw) {
  const l = [], adim = 24 / mw.length;
  mw.forEach((x, s) => { if (x > 1e-6) { if (l.at(-1)?.[1] === s) l.at(-1)[1] = s + 1; else l.push([s, s + 1]); } });
  return l.map(([a, b]) => `${saatYaz(a * adim)}-${saatYaz(b * adim)}`).join(", ") || "çalışmaz";
}
const saatYaz = (x) => `${iki(Math.floor(x))}:${iki(Math.round(60 * (x % 1)))}`;
const kesin = (g) => { const p = u.proje().ptf; return !p || p.sentetik ? null : gunBul(p, g); };

function uyarilar(bugun, yarin, simdi) {
  const p = u.proje(), l = [], ekle = (metin, ekran, dugme) => l.push([metin, ekran, dugme]);
  if (!p.ptf || p.ptf.sentetik) ekle("Fiyatlar örnektir. Gerçek fiyat gelmeden plan ve gelir gerçek değildir.", "piyasa", "Gerçek fiyatı al");
  else {
    const son = gunEkle(p.ptf.ilk_gun, p.ptf.fiyat_tl_mwh.length / 24 - 1);
    if (son < bugun) ekle(`Projedeki son fiyat ${tarihYaz(son)} gününün. Tahmin eski fiyatla yapılıyor.`, "piyasa", "Fiyatı güncelle");
    else if (son < yarin && simdi >= 840) ekle("Yarının fiyatı açıklanmış olmalı, projede henüz yok.", "piyasa", "Fiyatı güncelle");
    else if (p.ptf.on_gun === yarin && simdi >= 840) ekle("Projedeki yarın fiyatı ön fiyat. Kesinleşmiş olmalı.", "piyasa", "Fiyatı güncelle");
  }
  p.santraller.forEach((s, i) => {
    if (!gunPlani(i, yarin)) ekle(`${s.ad}: yarın için plan yok.${simdi < 750 ? " Teklif 12:30'da kapanır." : ""}`, "piyasa", "Haftayı planla");
    const a = p.tesisler?.[i]?.isletme, eksik = (a?.gunluk ?? []).filter((g) => g.plan_mw && !g.gercek_mw && g.tarih < bugun).length;
    if (eksik) ekle(`${s.ad}: ${sayi(eksik)} günün gerçekleşen üretimi yazılmadı.`, "takip", "Üretimi yaz");
  });
  const hazir = bitenHaftalar();
  if (hazir.length) ekle(`${sayi(hazir.length)} haftalık planın haftası bitti. Karnesine bakabilirsiniz.`, "karne", "Karneye bak");
  return l;
}
function gunKarti(ad, gun) {
  const p = u.proje(), f = kesin(gun), durum = !f ? "tahmin" : p.ptf.on_gun === gun ? "ön fiyat" : "kesin fiyat", l = p.santraller.map((s, i) => ({ s, i, plan: gunPlani(i, gun) })), dolu = l.filter((x) => x.plan);
  if (!dolu.length) return kart(`${ad}, ${tarihYaz(gun)}`, h("p", {}, "Bu gün için plan yok. Piyasa fiyatları ekranında haftayı optimize edin veya günlük planı onaylayın."), h("div", { class: "ust" }, h("button", { onclick: () => u.git("piyasa") }, "Haftalık optimizasyon"), h("button", { onclick: () => u.git("takvim") }, "Günlük plan")));
  const gelir = (x) => topla(x.plan.mw.map((mw, s) => mw * (f ?? x.plan.fiyat)[s]));
  return kart(`${ad}, ${tarihYaz(gun)}`, h("div", { class: "olculer" }, olcu("Üretim", sayi(topla(dolu.flatMap((x) => x.plan.mw)), 1), "MWh"), olcu(`Satış, ${durum} ile`, ...birimIkili(topla(dolu.map(gelir)), "TL"))),
    h("div", { class: "tablo" }, h("table", { "data-gun": gun }, h("thead", {}, h("tr", {}, ["Santral", "Çalışma saatleri", "Üretim MWh", "Satış TL", "Gün sonu göl hm³", "Göl seviyesi m"].map((x) => h("th", {}, basligi(x))))), h("tbody", {}, l.map(({ s, i, plan }) => h("tr", {}, (plan ? [[s.ad, h("small", { class: "not", style: "display:block" }, plan.kaynak)], araliklar(plan.adimlar ?? plan.mw), sayi(topla(plan.mw), 1), olcuDeger(gelir({ plan }), "TL"), olcuDeger(plan.hacim, "hm³", 2), sayi(seviye(i, plan.hacim), 1)] : [s.ad, "plan yok", "", "", "", ""]).map((x) => h("td", {}, x))))))),
    not("Satış, üretimin o saatin fiyatıyla çarpımıdır; açma kapama gideri düşülmez. Göl seviyesi dere yatağından ölçülür."));
}
export function ekran() {
  const bugun = u.acilis().bugun, yarin = gunEkle(bugun, 1), simdi = trSaati(), l = uyarilar(bugun, yarin, simdi);
  return [baslik("gunici", "Bugün"), h("p", {}, h("b", {}, tarihYaz(bugun)), `. ${gopDurumu(simdi)}`),
    kart("Yapılacaklar", l.length ? h("div", { class: "tablo metin", id: "bugun-isler" }, h("table", {}, h("tbody", {}, l.map(([metin, ekran, dugme]) => h("tr", {}, h("td", {}, metin), h("td", {}, h("button", { onclick: () => u.git(ekran) }, dugme))))))) : h("p", { class: "bilgi iyi" }, "Bekleyen iş yok.")),
    gunKarti("Bugün", bugun), gunKarti("Yarın", yarin)];
}
