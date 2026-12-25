// Suyun değeri: yağış belirsizken bugün mü üretmeli, suyu sonraya mı saklamalı. Kurallar: docs/kararlar/0022-suyun-degeri.md
import { aylar, h, isi, RENK, sayi, zamanGrafikleri } from "./grafik.js";
import { baslik, bilgi, dusuEgrisi, hesapGirdisi, kart, not, olcu, seviye, tesis } from "./ekranlar.js";
import { birimli, birimIkili, olcuDeger } from "./olcu.js";

let u, calisan = false;
const sonuclar = new Map();
export const bagla = (uygulama) => { u = uygulama; };
const SINIF = ["çok kurak", "kurak", "normal", "sulu", "çok sulu"];

function girdi() {
  const i = u.secili(), g = hesapGirdisi(i), t = tesis(i), s = u.proje().santraller[i], a = t.isletme ?? {}, r = s.rezervuar, d = t.suDegeri ?? {};
  return { akis_m3s: g.akis_m3s, can_suyu_orani: g.can_suyu_orani, rezervuar: g.rezervuar, turbin_maks_m3s: s.santral.turbin_maks_m3s, santral: g.santral, dusu_egrisi: dusuEgrisi(i), ptf: g.ptf, ortalama_fiyat_tl_mwh: g.ptf ? null : g.ortalama_fiyat_tl_mwh, baslangic: a.baslangic ?? u.acilis().bugun, hacim_hm3: Math.min(r.maks_hm3, Math.max(r.min_hm3, a.hacim_hm3 ?? r.baslangic_hm3)), bugunku_akis_m3s: a.bugunku_akis ?? null, akis_degisimi: d.akis_degisimi ?? 0.5, akis_surekliligi: d.akis_surekliligi ?? 0.8 };
}
export async function suDegeriEkrani() {
  const t = tesis(), s = u.proje().santraller[u.secili()], g = girdi(), k = JSON.stringify(g), ust = baslik("sudegeri", "Suyu bugün mü kullanmalı, sonra mı?");
  if (s.rezervuar.maks_hm3 - s.rezervuar.min_hm3 < 1e-6) return [ust, bilgi("Bu santralde su saklanacak göl yok. Gelen su hemen kullanılır.")];
  if (!sonuclar.has(k)) { try { sonuclar.set(k, await u.istek("su_degeri", g)); } catch (e) { return [ust, h("p", { class: "bilgi hata" }, e.message)]; } }
  const r = sonuclar.get(k), a = (t.isletme ??= { gun: 7, baslangic: g.baslangic, hacim_hm3: g.hacim_hm3, gunluk: [] }), hedef = r.hedef_hm3[a.gun] ?? r.hedef_hm3[7];
  const alan = (ad, ek) => u.sayiAlani({ ...ek, deger: g[ad], yaz: (x) => { (t.suDegeri ??= {})[ad] = x; setTimeout(u.ciz, 0); } });
  const haftalar = Array.from({ length: 52 }, (_, i) => { const d = new Date(Date.UTC(2026, 0, 1 + 7 * i)); return `${d.getUTCDate()} ${aylar[d.getUTCMonth()]}`; }), kot = (d) => d.map((v) => seviye(u.secili(), v));
  const oneri = r.calisma_saati >= 160 ? ["Bu hafta sürekli üretin. ", "Su şimdi kullanılmazsa ileride daha çok kazandırmaz."] : r.calisma_saati < 1 ? ["Bu hafta suyu saklayın. ", "Aynı su ileride daha çok kazandırır."] : [`Bu hafta ${sayi(r.calisma_saati)} saat tam yükle üretin. `, `Fiyat ${birimli(r.esik_tl_mwh, "TL/MWh")} veya üstündeyken çalışın, kalan suyu saklayın.`];
  return [ust, not("Göldeki su bugün türbinlenirse bugünkü fiyata satılır, saklanırsa ileride daha pahalı bir saatte satılabilir. Suyun değeri, saklanan suyun ileride kazandıracağı paradır: bugünkü fiyat bundan yüksekse üretin, düşükse bekleyin."),
    r.depo_gun < 14 ? bilgi(`Bu göl ortalama akışla ${sayi(r.depo_gun, 1)} günde dolar, haftadan haftaya su saklayamaz. Ne zaman üretileceğine saatlik simülasyon karar verir; aşağıdaki hesap yalnız fikir verir.`) : h("p", { class: "bilgi iyi" }, h("b", {}, oneri[0]), oneri[1]),
    h("div", { class: "olculer" }, olcu("Saklanan suyun değeri", ...birimIkili(r.bugun_tl_mwh, "TL/MWh")), olcu("Bu haftanın ortalama fiyatı", ...birimIkili(r.hafta_ortalama_tl_mwh, "TL/MWh")), olcu("En pahalı saat", ...birimIkili(r.hafta_en_pahali_tl_mwh, "TL/MWh")), olcu("Akış durumu", SINIF[r.akis_sinifi])),
    kart("Göl önümüzdeki 26 haftada nereye gider?", zamanGrafikleri(Array.from({ length: 27 }, (_, i) => i ? `${i}. hafta` : "bugün"), [{ ad: "Göl hacmi", birim: "hm³", basamak: 1, boy: 230, sinirlar: [["dolu", s.rezervuar.maks_hm3], ["en az", s.rezervuar.min_hm3]], bant: { ad: "onda sekiz olasılık", alt: r.yakin.p10, ust: r.yakin.p90 }, seriler: [{ ad: "Orta durum", renk: RENK.mavi, veri: r.yakin.p50 }] }]).el,
      r.depo_gun >= 14 && h("div", { class: "ust" }, h("button", { class: "ana", onclick: () => { u.degistir(() => { a.son_hacim_hm3 = +hedef.toFixed(4); }); u.simuleEt(a.gun in r.hedef_hm3 ? a.gun : 7); } }, `Simülasyon sonunda ${birimli(hedef, "hm³", 1)} bırak ve simüle et`)), r.depo_gun >= 14 && not("Bu hedef, uzun dönemin hesabını günlük ve haftalık plana taşır.")),
    kart(null, isi({ baslik: "Saklanan suyun değeri", birim: "TL/MWh", etiket: "göl \\ ay", satirlar: r.tablo.map((x) => `%${sayi(100 * x.doluluk)} dolu`), sutunlar: aylar, hucreler: r.tablo.map((x) => x.deger.map((v, i) => ({ deger: v - r.hafta_ortalama_tl_mwh, metin: `${aylar[i]}, göl %${sayi(100 * x.doluluk)} dolu: ${birimli(v, "TL/MWh")}`, yazi: olcuDeger(v, "TL/MWh") }))) }), not("Mavi: su bu haftanın ortalama fiyatından değerli, saklamaya eğilin. Turuncu: su ucuz, kullanın. Normal akış içindir.")),
    kart("Belirsizliği hesaba katmak ne kazandırır?", h("div", { class: "olculer" }, olcu("Yılda ek gelir", ...birimIkili(r.kazanc_tl, "TL")), olcu("Kötü yılda gelir", ...birimIkili(r.sonuc.belirsiz.kotu_tl / 1e6, "milyon TL", 1)), olcu("Boşa akan su", sayi(r.sonuc.belirsiz.savak_hm3, 1), "hm³/yıl")), h("p", {}, `Her yılı ortalama yağışlı sanan işletme yılda ${birimli(r.sonuc.ortalama.gelir_tl / 1e6, "milyon TL", 1)}, yağışın belirsiz olduğunu bilen ${birimli(r.sonuc.belirsiz.gelir_tl / 1e6, "milyon TL", 1)} kazanır. 400 olası yağış yolunda denendi.`),
        alan("akis_degisimi", { ad: "Akışın haftalık değişkenliği", birim: "%", carpan: 0.01, alt: 0, ust: 200 }), alan("akis_surekliligi", { ad: "Bu haftanın gelecek haftaya benzerliği", birim: "%", carpan: 0.01, alt: 0, ust: 99 }), not("Bu iki değer başlangıç varsayımıdır; akım ölçümünüz varsa ondan yazın.")),
    kart("Yıl boyunca göl kotu", zamanGrafikleri(haftalar, [{ ad: "Göl kotu", birim: "m, dereden", basamak: 1, boy: 200, sinirlar: [], bant: { ad: "onda sekiz olasılık", alt: kot(r.bant.p10), ust: kot(r.bant.p90) }, seriler: [{ ad: "Orta durum", renk: RENK.koyu, veri: kot(r.bant.p50) }] }]).el, not("Bu karar kuralıyla işletilen gölün uzun dönemdeki seviyesi. Fiyat belirsizliği hesaba katılmaz."))];
}
