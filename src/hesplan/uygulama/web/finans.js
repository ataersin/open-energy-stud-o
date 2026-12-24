// Kredi ve YEKDEM ekranı: yıl yıl para, borç karşılama ve teşvik. Kurallar: docs/kararlar/0013-turkiye-ekonomisi.md
import { cubuk, egri, h, RENK, sayi } from "./grafik.js";
import { baslik, bilgi, hesapGirdisi, kart, not, olcu, secim } from "./ekranlar.js";
import { kuralTablosu } from "./masa.js";

let u;
const MN = 1e6, sonuclar = new Map();
export const bagla = (uygulama) => { u = uygulama; };
const yuzde = (x) => x === null ? "yok" : "%" + sayi(100 * x, 1);
const kat = (x) => x === null ? "borç yok" : sayi(x, 2);
const ayar = () => (u.proje().finans ??= {});

function sonuc(r) {
  const y = r.yekdem_iyi ? r.yekdem : r.ptf, yil = y.yillar, tl = y.tl_duzeyi, insaat = yil.findIndex((x) => x.yatirim === 0), reel = (x, i) => x / tl[i] / MN;
  const etiket = yil.map((x) => String(x.yil)), borclu = yil.filter((x) => x.dscr !== null), dar = y.en_dusuk_dscr !== null && y.en_dusuk_dscr < 1.2, acik = y.ek_para_tl > 0;
  const karar = y.npv_tl <= 0 ? "Bu şartlarla ortakların parası istenen kazancı getirmiyor." : dar ? "Proje kazandırıyor ama kredinin taksitleri zorluyor." : "Proje hem kazandırıyor hem kredisini rahat ödüyor.";
  let birikim = 0;
  
  const fiyat = (n) => n.yillar.map((x, i) => x.fiyat === null ? null : [x.yil, x.fiyat / n.tl_duzeyi[i]]).filter(Boolean).slice(0, 15);
  return [kart(null, h("h2", {}, karar), h("p", {}, r.yekdem ? (r.yekdem_iyi ? "Bu fiyat beklentisiyle YEKDEM, piyasada satmaktan daha çok kazandırıyor." : "Bu fiyat beklentisiyle piyasada satmak, YEKDEM'den daha çok kazandırıyor.") : `Santral ${r.isletme_yili} yılında açılıyor. Bugünkü YEKDEM 2030 sonuna kadar açılanları kapsar, bu yüzden yalnız PTF hesaplandı.`),
      h("div", { class: "olculer" }, olcu("Ortakların koyduğu para", sayi(y.ozkaynak_tl / MN), "milyon TL"), olcu("Ortakların NPV'si", sayi(y.npv_tl / MN), "milyon TL"), olcu("Reel getiri", yuzde(y.irr_reel), "yıllık"), olcu("Dolar getirisi", yuzde(y.irr_dolar), "yıllık"), olcu("Geri ödeme", y.geri_odeme_yil === null ? "ödemiyor" : sayi(y.geri_odeme_yil, 1), y.geri_odeme_yil === null ? "" : "yıl"), olcu("En zor yılda borç karşılama", kat(y.en_dusuk_dscr))),
      dar && bilgi(`En zor yılda eldeki para taksitin ${sayi(y.en_dusuk_dscr, 2)} katı. 1,20 altı bu hesapta dar sayılır. ${r.en_cok_kredi > 0 ? `Kredi payı en çok %${sayi(100 * r.en_cok_kredi)} olursa sınırın üstünde kalır.` : "Kredi payını azaltmak yetmiyor; vade uzamalı veya faiz düşmeli."}`),
      acik && bilgi(`İşletme yıllarında ortakların toplam ${sayi(y.ek_para_tl / MN)} milyon TL daha koyması gerekiyor.`), not("Bütün tutarlar bugünün parasıyladır; enflasyon ayıklanmıştır.")),
    h("div", { class: "ikili" },
      borclu.length > 0 && kart(null, cubuk({ baslik: "Taksit ve onu ödeyecek para", birim: "milyon TL", etiketler: borclu.map((x) => String(x.yil)), seriler: [{ ad: "Eldeki para", renk: RENK.mavi, veri: borclu.map((x) => reel(x.proje, yil.indexOf(x))) }, { ad: "Taksit ve faiz", renk: RENK.turuncu, veri: borclu.map((x) => reel(x.borc_odeme, yil.indexOf(x))) }], not: "Mavi çubuk her yıl turuncudan belirgin uzun olmalı." })),
      kart(null, egri({ baslik: "Ortakların birikmiş parası", birim: "milyon TL", xBirim: "yıl", xBasamak: -1, basamak: 0, seriler: [{ ad: "Birikmiş", renk: RENK.mavi, alan: true, noktalar: yil.map((x, i) => [x.yil, birikim += y.reel[i] / MN]) }], not: "Çizgi sıfırı geçtiği yıl konan para geri alınmış olur." })),
      kart(null, egri({ baslik: "Satış fiyatı: YEKDEM ve PTF", birim: "TL/MWh, bugünün parası", xBirim: "yıl", xBasamak: -1, basamak: 0, seriler: [...(r.yekdem ? [{ ad: "YEKDEM", renk: RENK.turuncu, noktalar: fiyat(r.yekdem) }] : []), { ad: "PTF", renk: RENK.mavi, noktalar: fiyat(r.ptf) }], not: "YEKDEM 10 yıl sürer, sonra PTF'ye dönülür. Fiyatı kur ve enflasyonla güncellenir, dolar tavanını aşamaz." })),
      kart(null, cubuk({ baslik: "Yıllık gelir nereye gidiyor?", birim: "milyon TL", etiketler: ["Gelir", "İşletme", "Şebeke", "Vergi", "Kredi", "Kalan"], basamak: 1, seriler: [{ ad: "İlk 5 yılın ortalaması", renk: RENK.mavi, renklerim: [RENK.mavi, ...Array(4).fill(RENK.turuncu), RENK.koyu], veri: ["gelir", "isletme", "bedeller", "vergi", "borc_odeme", "ozkaynak"].map((k) => yil.slice(insaat, insaat + 5).reduce((t, x, i, d) => t + reel(x[k], insaat + i) / d.length, 0)) }], not: "İşletmenin ilk 5 yılının ortalaması. Şebeke çubuğunda DSİ bedelleri de vardır; kalan ortaklarındır." })),
      kart(null, egri({ baslik: "Kredi payına göre en zor yıl", birim: "borç karşılama", xBirim: "% kredi", xBasamak: 0, basamak: 2, seriler: [{ ad: "Borç karşılama", renk: RENK.mavi, noktalar: r.kredi_egrisi.filter((x) => x[1] !== null && x[0] >= 0.3).map((x) => [100 * x[0], x[1]]) }], yatay: [["sınır 1,20", 1.2]] })),
      kart(null, egri({ baslik: "Kredi payına göre ortakların getirisi", birim: "% reel", xBirim: "% kredi", xBasamak: 0, basamak: 1, seriler: [{ ad: "Getiri", renk: RENK.mavi, noktalar: r.kredi_egrisi.filter((x) => x[2] !== null).map((x) => [100 * x[0], 100 * x[2]]) }], not: "Kredi getiriyi büyütür, zor yılda sıkışma riskini de büyütür." }))),
    kart("Şartlar kötüleşirse", h("div", { class: "tablo" }, h("table", {}, h("thead", {}, h("tr", {}, ["Durum", "NPV, milyon TL", "Reel getiri", "En zor yılda borç karşılama"].map((x) => h("th", {}, x)))), h("tbody", {}, r.denemeler.map(([ad, npv, irr, d]) => h("tr", {}, h("td", {}, ad), h("td", {}, sayi(npv / MN)), h("td", {}, yuzde(irr)), h("td", {}, kat(d))))))),
      not("Dolar artışı işletmenin ilk yılında bir kez olur. YEKDEM fiyatının %60'ı kura bağlı olduğu için uzun dönemde gelir de artar, ama ilk taksitler zorlaşır.")),
    h("details", { class: "kart" }, h("summary", {}, "Yıl yıl tablo"), h("div", { class: "tablo" }, h("table", {}, h("thead", {}, h("tr", {}, ["Yıl", "Fiyat, TL/MWh", "Gelir", "İşletme", "Şebeke, DSİ", "Vergi", "Kredi", "Ortaklara", "Dolar kuru"].map((x) => h("th", {}, x)))), h("tbody", {}, yil.map((x, i) => h("tr", {}, h("td", {}, etiket[i]), h("td", {}, x.fiyat === null ? "inşaat" : sayi(x.fiyat)), ...["gelir", "isletme", "bedeller", "vergi", "borc_odeme", "ozkaynak"].map((k) => h("td", {}, sayi(x[k] / MN))), h("td", {}, sayi(y.kur[i], 1))))))), not("Bu tablodaki tutarlar o yılın parasıyla, milyon TL'dir."))];
}
const alan = (k, ad, birim, ek = {}) => { const a = ayar(); return u.sayiAlani({ alt: 0, bos: true, ...ek, ad, birim, deger: a[k] ?? u.acilis().finans[k], yaz: (x) => { if (x === null) delete a[k]; else a[k] = x; setTimeout(u.ciz, 0); } }); };
const oran = (k, ad, ek = {}) => alan(k, ad, "%", { carpan: 0.01, ust: 100, ...ek });

export function finansEkrani() {
  const a = ayar(), v = u.acilis().finans, g = { ...hesapGirdisi(), finans: a }, k = u.projeNo() + JSON.stringify(g), yer = h("div", {}), hazir = sonuclar.get(k), y = u.acilis().yekdem;
  if (hazir) yer.append(...sonuc(hazir).filter(Boolean));
  else { yer.append(kart(null, h("p", {}, "Yıl yıl nakit akışı hesaplanıyor…"))); u.istek("finansman", g).then((r) => { sonuclar.set(k, r); yer.replaceChildren(...sonuc(r).filter(Boolean)); }, (e) => yer.replaceChildren(h("p", { class: "bilgi hata" }, e.message))); }
  const doviz = a.kredi_dolar ?? v.kredi_dolar;
  return [baslik("finans", "Kredi ve YEKDEM", h("button", { onclick: () => { delete u.proje().finans; u.degistir(() => {}); u.ciz(); } }, "Başlangıç değerlerine dön")), yer,
    h("div", { class: "izgara" },
      kart("Kredi", oran("kredi_orani", "Yatırımın krediyle ödenen kısmı", { ust: 95 }), secim("Kredinin parası", doviz ? "usd" : "tl", [["usd", "Dolar"], ["tl", "TL"]], (x) => { a.kredi_dolar = x === "usd"; a.faiz = x === "usd" ? 0.09 : 0.3; }), oran("faiz", "Yıllık faiz", { ust: 200 }), alan("vade_yil", "Geri ödeme süresi", "yıl", { alt: 1, ust: 40, tam: true }), not("Kredi şartları varsayımdır; bankanın teklifini yazın. İnşaatta faiz borca eklenir, ana para eşit taksitle ödenir.")),
      kart("YEKDEM", secim("Santral tipi", a.yekdem_tipi ?? v.yekdem_tipi, Object.entries(y).map(([kod, x]) => [kod, `${x.ad}, ${sayi(x.tl_mwh)} TL/MWh`]), (x) => { a.yekdem_tipi = x; }), oran("yerli_aksam_payi", "Yerli aksam desteğinin alınan kısmı", { ipucu: "Tam destek 807 TL/MWh, 5 yıl sürer." }), alan("ilk_yil", "Yatırımın başladığı yıl", "", { alt: 2020, ust: 2100, tam: true }), not("Fiyatlar Aralık 2026 dönemidir. Her dönem değişir.")),
      kart("Enflasyon ve kur", oran("enflasyon_1", "Enflasyon, gelecek yıl", { ust: 500 }), oran("enflasyon_2", "Enflasyon, 2. yıl", { ust: 500 }), oran("enflasyon_5", "Enflasyon, 5. yıl", { ust: 500 }), oran("enflasyon_uzun", "Enflasyon, 10. yıl ve sonrası", { ust: 500 }), oran("dolar_enflasyonu", "ABD enflasyonu"), oran("reel_kur_degisimi", "Doların reel değişimi, yılda", { alt: -50 }), oran("reel_ptf_degisimi", "PTF'nin reel değişimi, yılda", { alt: -50 }), not("İlk üç değer TCMB'nin Aralık 2026 anketinden, sonrası varsayımdır. Boş kutu başlangıç değerini kullanır.")),
      kart("Şebeke ve DSİ bedelleri", alan("iletim_tl_mwh", "İletim ve sistem işletim", "TL/MWh"), alan("iletim_tl_mw_yil", "İletim sabit bedeli", "TL/MW-yıl", { ipucu: "2026'da bölgeye göre 123.430 ile 273.224 arasında." }), alan("dsi_havza_tl_mwh", "DSİ havza izleme bedeli", "TL/MWh"), alan("kaynak_katki_tl_mwh", "DSİ kaynak katkı payı", "TL/MWh", { ipucu: "İhalede teklif edilen bedel. Proje için belli değilse 0 kalır." }), alan("amortisman_yil", "Vergide amortisman süresi", "yıl", { alt: 1, ust: 100, tam: true }), h("p", { class: "not" }, "Vergi oranı, iskonto, işletme ve inşaat süresi ", h("button", { class: "sade", onclick: () => u.git("ayarlar") }, "Hesap ayarları"), " ekranındadır."))),
    kuralTablosu(u.acilis().kurallar.filter((k) => ["yekdem", "bedel"].includes(k.konu)), "finans-kurallari")];
}
