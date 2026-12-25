// Gün içi plan: şimdiki durumdan saatlik ünite ve yük kararı, yenilenen planın denemesi. Kurallar: docs/kararlar/0016-gun-ici-plan.md
import { kayitNotu, olcumAni } from "./olcumkural.js";
import { cubuk, egri, h, RENK, sayi, zamanGrafikleri } from "./grafik.js";
import { baslik, bilgi, debiYaz, dusuEgrisi, hesapGirdisi, kart, not, olcu, secim, tesis } from "./ekranlar.js";
import { sayiUyarisi } from "./sayioku.js";
import { modelTahmini, yagisOrani } from "./takvim.js";
import { birimli, birimIkili, birimi, basligi, olcuDeger } from "./olcu.js";

const planlar = new Map(), denemeler = new Map();
let u, calisan = null, tohum = 1;
export const bagla = (uygulama) => { u = uygulama; };
const santral = () => u.proje().santraller[u.secili()], ss = (k) => `${String(k % 24).padStart(2, "0")}:00`;
const VARSAYILAN = { sapma_orani: 0.03, deneme_gunu: 5, su_hatasi: 0.2, fiyat_hatasi: 0.1 };

export function varsayilan() { delete ayar().saat; }  // saat girdi değil, ekranın açıldığı andır
function ayar() {
  const s = santral(), t = tesis(), a = (t.gunici ??= {});
  a.saat ??= olcumAni(Date.now() / 1000).saat; a.unite ??= s.santral.makine?.bastaki_unite ?? 0; a.sure_saat ??= 12;
  a.hacim_hm3 = Math.min(s.rezervuar.maks_hm3, Math.max(s.rezervuar.min_hm3, a.hacim_hm3 ?? t.isletme?.hacim_hm3 ?? s.rezervuar.baslangic_hm3));
  const l = s.santral.makine?.uniteler;
  if (l) { delete a.unite; a.calisan = l.filter((x) => (x.durum ?? "hazir") === "hazir" && (a.calisan ? a.calisan.includes(x.kimlik) : x.baslangicta_calisiyor)).map((x) => x.kimlik); }  // farklı ünitelerde hangilerinin çalıştığı yazılır
  else { delete a.calisan; a.unite = Math.min(a.unite, s.santral.makine?.unite_sayisi ?? 1); }
  return a;
}
function girdi() {
  const g = hesapGirdisi(), s = santral(), t = tesis(), a = ayar(), i = t.isletme ?? {};
  return { ...VARSAYILAN, akis_m3s: g.akis_m3s, can_suyu_orani: g.can_suyu_orani, santral: g.santral, rezervuar: g.rezervuar, dusu_egrisi: dusuEgrisi(), yagis_normal_mm: t.yagis_mm ?? null, hava: i.hava ?? null, nehir: i.nehir ?? null, yagis_modeli: yagisOrani(i), model: modelTahmini(i, t), ptf: g.ptf, ortalama_fiyat_tl_mwh: g.ptf ? null : g.ortalama_fiyat_tl_mwh, baslangic: a.gun ?? u.acilis().bugun, ...a };
}
const DENEME = ["deneme_gunu", "su_hatasi", "fiyat_hatasi", "rampa_orani"], SIMDI = ["rampa_orani", "saat", "unite", "calisan", "sure_saat", "akis_simdi_m3s", "bilinen_fiyat", "satilan_mw"];
const anahtar = (haric, ek = "") => u.projeNo() + JSON.stringify(Object.fromEntries(Object.entries(girdi()).filter(([k]) => !haric.includes(k)))) + ek;

export { ayar as durumAyari, girdi as durumGirdisi };
export function seriKutusu(k, ad, ipucu) {
  const a = ayar();
  const e = h("textarea", { id: "gi-" + k, rows: 3, class: "genis-metin", placeholder: "2100 2050 1980 …", onchange: () => { const x = e.value.trim() ? e.value.trim().split(/[\s;]+/).map(u.sayiOku) : []; if (x.some(Number.isNaN) || x.length > 48) return u.bildir("Değer alınmadı. " + (e.value.trim().split(/[\s;]+/).map((v) => sayiUyarisi(v)).find(Boolean) ?? "En çok 48 sayı yazın, aralarında boşluk olsun."), true); u.degistir(() => { if (x.length) a[k] = x; else delete a[k]; }); u.ciz(); } }, (a[k] ?? []).map((x) => String(x).replace(".", ",")).join(" ")); return h("div", { style: "margin-top:10px" }, h("label", { for: "gi-" + k }, ad), h("small", { class: "not", style: "display:block" }, ipucu), e);
}

export function gunIciEkrani() {
  const a = ayar(), t = tesis(), s = santral(), m = s.santral.makine, r = s.rezervuar, ciz = () => setTimeout(u.ciz, 0), kp = anahtar(DENEME), kd = anahtar(SIMDI, tohum);
  const isle = (ad, op, harita, k) => u.dene(async () => {
    if (calisan) return;
    calisan = ad; u.bildir(ad === "plan" ? "Plan hesaplanıyor" : "Günler deneniyor, bir dakikayı bulabilir"); u.ciz();
    try { harita.set(k, await u.istek(op, { ...girdi(), tohum })); u.bildir("Hesap hazır."); } finally { calisan = null; if (u.gorunum() === "gunici") u.ciz(); }
  });
  const alan = (k, ek) => u.sayiAlani({ alt: 0, ...ek, deger: a[k] ?? ek.varsayilan, yaz: (x) => { if (x === null) delete a[k]; else a[k] = x; ciz(); } });
  const gun = h("input", { type: "date", id: "gi-gun", value: a.gun ?? u.acilis().bugun, onchange: () => { if (gun.value) { u.degistir(() => { a.gun = gun.value; }); u.ciz(); } } });
  const p = planlar.get(kp), d = denemeler.get(kd);
  return [baslik("gunici", "Gün içi plan", h("button", { class: "ana", disabled: !!calisan, onclick: isle("plan", "gun_ici", planlar, kp) }, calisan === "plan" ? "Hesaplanıyor…" : "Şu andan planla")),
    not("Santralin şu anki durumunu yazın. Kalan saatlerde kaç ünitenin hangi yükte çalışacağını bulur. Akış veya fiyat değişince yeni değeri yazıp yeniden planlayın."),
    ...(p ? planGorunumu(p, m) : [bilgi(planlar.size ? "Girdiler değişti. Şu andan planla düğmesine basın." : "Şu andan planla düğmesine basın.")]),
    h("div", { class: "izgara" },
      kart("Şu anki durum", t.olcum_kaydi && (t.olcum_kaydi.zaman_kaynagi === "sutun" && t.olcum_kaydi.kaynak !== "deneme" ? not : bilgi)(kayitNotu(t.olcum_kaydi, a)), h("div", { class: "alan genis" }, h("label", { for: "gi-gun" }, "Gün"), gun), secim("Saat", a.saat, Array.from({ length: 24 }, (_, k) => [k, ss(k)]), (v) => { a.saat = v; }), alan("hacim_hm3", { ad: "Göl hacmi", birim: "hm³", alt: r.min_hm3, ust: r.maks_hm3 }), alan("akis_simdi_m3s", { ad: "Ölçülen akış", birim: "m³/s", bos: true, ipucu: "Boş bırakılırsa tahmin kullanılır." }),
        m?.uniteler ? calisanlar(m, a) : alan("unite", { ad: "Çalışan ünite", birim: "adet", ust: m?.unite_sayisi ?? 1, tam: true }), alan("sure_saat", { ad: "Son açma kapamadan beri", birim: "saat", ust: 1000 }), !m && bilgi("Türbin tipi seçilmediği için santral tek ünite ve sabit verimle hesaplanır.")),
      kart("Fiyat ve satış", seriKutusu("bilinen_fiyat", "Açıklanan PTF", "Saat 00:00'dan başlayarak, TL/MWh. Yarın da açıklandıysa 48 saat yazın. Boşsa tahmin kullanılır."), seriKutusu("satilan_mw", "Bugün için satılan üretim", "Saat 00:00'dan başlayarak, MW. Yazılırsa plan sattığınızdan sapmanın bedelini de hesaplar."), alan("sapma_orani", { ad: "Sapmanın bedeli, fiyatın", birim: "%", carpan: 0.01, ust: 100, varsayilan: 0.03 })),
      kart("Yeniden planlamayı dene", alan("deneme_gunu", { ad: "Denenecek gün", birim: "gün", alt: 1, ust: 20, tam: true, varsayilan: 5 }), alan("su_hatasi", { ad: "Akış tahmin hatası", birim: "%", carpan: 0.01, ust: 100, varsayilan: 0.2 }), alan("fiyat_hatasi", { ad: "Fiyat tahmin hatası", birim: "%", carpan: 0.01, ust: 100, varsayilan: 0.1 }), h("button", { disabled: !!calisan, onclick: isle("deneme", "gun_ici_deneme", denemeler, kd) }, calisan === "deneme" ? "Deneniyor…" : "Günleri dene"), d && h("button", { class: "sade", onclick: () => { tohum++; u.ciz(); } }, "Başka günler üret"),
        not("Tahminden sapan uydurma günler üretir. Sabahki planı bozmadan uygulamakla gün içinde yenilemeyi karşılaştırır."))),
    ...(d ? denemeGorunumu(d) : [])];
}

export const calisanlar = (m, a) => h("fieldset", { class: "secenekler" }, h("legend", {}, "Çalışan üniteler"), m.uniteler.map((x) => { const hazir = (x.durum ?? "hazir") === "hazir", e = h("input", { type: "checkbox", checked: a.calisan.includes(x.kimlik), disabled: !hazir, onchange: () => { u.degistir(() => { a.calisan = m.uniteler.map((y) => y.kimlik).filter((k) => k === x.kimlik ? e.checked : a.calisan.includes(k)); }); u.ciz(); } }); return h("label", { class: "kutu" }, e, h("span", {}, x.kimlik + (hazir ? "" : x.durum === "bakim" ? " (bakımda)" : " (arızalı)"))); }));
// Bir saatte çalışan üniteler: eş ünitede sayısı, farklı ünitelerde adları
const acikAdlar = (p, i) => p.unite_adlari.filter((_, k) => p.unite_debi[i][k] > 0).join(" + ");
const cumle = (p, i) => p.unite_adlari ? p.unite[i] ? `${p.unite_adlari.map((ad, k) => [ad, p.unite_yuk[i][k]]).filter(([, y]) => y > 0).map(([ad, y]) => `${ad} %${sayi(100 * y)} yükte`).join(", ")} çalışsın (toplam ${debiYaz(p.turbin[i])} ${birimi("m³/s")})` : "Bütün üniteler dursun" : esCumle(p.unite[i], p.yuk[i], p.turbin[i]);
const esCumle = (n, yuk, q) => n ? `${n} ünite çalışsın, her biri %${sayi(100 * yuk)} yükte (toplam ${debiYaz(q)} ${birimi("m³/s")})` : "Bütün üniteler dursun";
const uniteAdi = (p, m) => p.unite_adlari?.[m] ?? `${m + 1}. ünite`;
function izgara(p) {  // satır ünite, sütun saat; renk yükü gösterir
  const n = p.unite.length, gunler = [[0, 24 - p.saat, "Bugün"], [24 - p.saat, n, "Yarın"]], renk = (y) => `rgb(${[232, 240, 243].map((v, i) => Math.round(v + ([18, 94, 128][i] - v) * Math.max(0, Math.min(1, (y - 0.2) / 0.8))))})`;
  return gunler.map(([a, b, ad]) => h("div", { class: "tablo" }, h("table", { class: "isi sik unite" }, h("thead", {}, h("tr", {}, h("th", {}, ad), Array.from({ length: 24 }, (_, k) => h("th", {}, String(k).padStart(2, "0"))))),
    h("tbody", {}, Array.from({ length: p.unite_sayisi }, (_, m) => h("tr", {}, h("th", {}, uniteAdi(p, m)), Array.from({ length: 24 }, (_, k) => { const i = ad === "Bugün" ? k - p.saat : a + k; if (i < a || i >= b) return h("td", {}, ""); const yuk = p.unite_yuk ? p.unite_yuk[i][m] : m < p.unite[i] ? p.yuk[i] : 0, acik = p.unite_yuk ? yuk > 0 : m < p.unite[i]; return h("td", { style: acik ? `background:${renk(yuk)};color:${yuk > 0.6 ? "#fff" : "#10262e"}` : "background:#f1f3f3", title: `${ad} ${ss(k)}, ${uniteAdi(p, m)}: ${acik ? `%${sayi(100 * yuk)} yük` : "duruyor"}` }, acik ? sayi(100 * yuk) : ""); }))),
      h("tr", { class: "ptf-satiri" }, h("th", {}, "PTF"), Array.from({ length: 24 }, (_, k) => { const i = ad === "Bugün" ? k - p.saat : a + k; return h("td", {}, i < a || i >= b ? "" : olcuDeger(p.fiyat[i], "TL/MWh")); }))))));
}
function planGorunumu(p, m) {
  const n = p.unite.length, bugun = 24 - p.saat, top = (d, a, b) => d.slice(a, b).reduce((x, y) => x + y, 0), degisim = [];
  for (let i = 1; i < n && degisim.length < 4; i++) { const [once, simdi] = [i - 1, i].map((k) => p.unite_adlari ? acikAdlar(p, k) : p.unite[k] && `${p.unite[k]} ünite`); if (once !== simdi) degisim.push(`${i < bugun ? "" : "yarın "}${ss(p.saat + i)} ${simdi || "dur"}`); }
  const t = p.paylasim, zaman = p.unite.map((_, i) => `${i < bugun ? "" : "yarın "}${ss(p.saat + i)}`), renkler = [RENK.mavi, RENK.turuncu, RENK.koyu, RENK.soluk];
  const seriler = [{ ad: "Plan", renk: RENK.mavi, veri: p.guc }]; if (p.satilan.length) seriler.push({ ad: "Satılan", renk: RENK.turuncu, veri: p.satilan });
  return [h("section", { class: "kart" }, h("p", { class: "bilgi iyi simdi" }, h("b", {}, `${ss(p.saat)}: `), cumle(p, 0) + ". ", degisim.length ? `Sonraki değişiklikler: ${degisim.join(", ")}.` : "Yarının sonuna kadar ünite sayısı değişmez."),
      h("div", { class: "olculer" }, olcu("Bugün kalan gelir", ...birimIkili(top(p.gelir, 0, bugun), "TL")), olcu("Yarın", ...birimIkili(top(p.gelir, bugun, n), "TL")), olcu("Bugün kalan üretim", sayi(top(p.guc, 0, bugun), 1), "MWh"), olcu("Yarın sonunda göl", ...birimIkili(p.hacim.at(-1), "hm³", 2))),
      h("h3", {}, "Hangi saatte kaç ünite, yüzde kaç yükte?"), ...izgara(p), not(`Alt satır PTF, ${birimi("TL/MWh")}. ${p.bilinen_fiyat ? `İlk ${p.bilinen_fiyat} saatin fiyatı sizin yazdığınız değerdir, kalanı` : "Fiyatlar"} tahmindir: ${p.fiyat_kaynagi}. Gelen su: ${p.su_kaynagi}.`)),
    kart(null, zamanGrafikleri(zaman, [{ ad: "PTF", birim: "TL/MWh", basamak: 0, boy: 120, seriler: [{ ad: "PTF", renk: RENK.koyu, veri: p.fiyat }] }, { ad: "Güç", birim: "MW", boy: 130, seriler }, { ad: "Gelen su", birim: "m³/s", boy: 110, seriler: [{ ad: "Gelen su", renk: RENK.mavi, veri: p.akis }] }, { ad: "Göl hacmi", birim: "hm³", basamak: 2, boy: 110, seriler: [{ ad: "Göl hacmi", renk: RENK.mavi, veri: p.hacim }] }]).el),
    ceyrekKarti(p, zaman),
    h("div", { class: "ikili" }, m && m.unite_sayisi > 1 && kart(null, egri({ baslik: t.adlar ? "Bu debiyi hangi üniteler geçirmeli?" : "Bu debiyi kaç ünite geçirmeli?", birim: "verim %", xBirim: "m³/s, santral toplamı", basamak: 0, sifirdan: false, seriler: t.verim.slice(0, 4).map((v, k) => ({ ad: t.adlar?.[k] ?? `${k + 1} ünite`, renk: renkler[k], noktalar: t.debi.map((q, i) => [q, v[i]]).filter(([, y]) => y !== null).map(([q, y]) => [q, 100 * y]) })) }),
        not(`Boru kaybı dahil. En verimli dağılım: ${t.araliklar.map((x) => `${debiYaz(x.bas_m3s)}-${debiYaz(x.son_m3s)} ${birimi("m³/s")} arası ${x.ad ?? `${x.unite} ünite`}`).join(", ")}. ${t.adlar ? "Debi, çalışan ünitelere en çok gücü verecek biçimde bölünür." : "Yük eş üniteler arasında eşit bölünür."}`)),
      kart("Saat saat", h("div", { class: "tablo uzun" }, h("table", {}, h("thead", {}, h("tr", {}, ["Saat", "PTF", "Ünite", "Yük %", "m³/s", "MW", "Verim %", "Gelir TL"].map((x) => h("th", {}, basligi(x))))), h("tbody", {}, p.unite.map((k, i) => h("tr", {}, h("td", {}, zaman[i]), h("td", {}, olcuDeger(p.fiyat[i], "TL/MWh")), h("td", {}, p.unite_adlari ? acikAdlar(p, i) || "-" : String(k)), h("td", {}, k ? sayi(100 * p.yuk[i]) : "-"), h("td", {}, debiYaz(p.turbin[i])), h("td", {}, olcuDeger(p.guc[i], "MW", 1)), h("td", {}, p.verim[i] === null ? "-" : sayi(100 * p.verim[i], 1)), h("td", {}, olcuDeger(p.gelir[i], "TL")))))))))];
}
// 15 dakikalık yük programı: saatin enerjisi korunur, üniteler yavaş yavaş yüklenir
function ceyrekKarti(p, zaman) {
  const a = ayar(), yer = h("div", {}, not("Hazırlanıyor…")), rampa = a.rampa_orani ?? 0.05, iki = (x) => String(x).padStart(2, "0"), ad = zaman.flatMap((z) => [0, 15, 30, 45].map((d) => z.replace(":00", `:${iki(d)}`)));
  const enCok = p.unite_adlari ? p.unite_en_cok_mw.reduce((x, y) => x + y, 0) : Math.max(p.unite_mw, ...p.guc.map((g, i) => p.unite[i] ? g / p.unite[i] : 0));
  const uniteler = p.unite_adlari ? { unite: p.unite_debi.map((s) => s.map((x) => +(x > 0))), unite_mw: p.unite_en_cok_mw, en_az_mw: p.unite_en_az_mw.map((x, k) => Math.min(x, p.unite_en_cok_mw[k])) } : { unite: p.unite, unite_mw: enCok, en_az_mw: Math.min(p.en_az_mw, enCok) };
  u.istek("ceyrek", { guc: p.guc, fiyat: p.fiyat, ...uniteler, rampa_orani: rampa }).then((r) => {
    const fark = r.eksik_mwh.reduce((x, y) => x + y, 0) + r.fazla_mwh.reduce((x, y) => x + y, 0), degisen = r.guc.map((x, i) => [x, i]).filter(([x, i]) => !i || Math.abs(x - r.guc[i - 1]) > 0.005 * enCok);
    const indir = u.dene(async () => { const dosya = await u.istek("belge_yaz", { proje_adi: u.proje().ad, ad: `15-dakika-${a.gun ?? u.acilis().bugun}.csv`, metin: ["Zaman;Yük MW", ...r.guc.map((x, i) => `${ad[i]};${x.toFixed(2).replace(".", ",")}`)].join("\r\n") + "\r\n", goster: true }); u.bildir(`15 dakikalık program yazıldı: ${dosya.dosya}`); });
    yer.replaceChildren(zamanGrafikleri(ad, [{ ad: "Yük", birim: "MW", boy: 160, seriler: [{ ad: "15 dakikalık program", renk: RENK.mavi, veri: r.guc }, { ad: "Saatlik plan", renk: RENK.soluk, veri: p.guc.flatMap((x) => [x, x, x, x]) }] }]).el,
      h("p", {}, fark < 0.05 ? "Her saatte satılan enerji tam olarak üretilir." : `Üniteler yavaş yüklendiği için toplam ${sayi(fark, 1)} MWh saatlik plandan sapar. Bu fark dengesizliğe yazılır; GİP'te kapatılabilir.`),
      h("details", {}, h("summary", {}, "Yükün değiştiği anlar"), h("div", { class: "tablo uzun" }, h("table", {}, h("thead", {}, h("tr", {}, ["Zaman", "Yeni yük MW"].map((x) => h("th", {}, basligi(x))))), h("tbody", {}, degisen.map(([x, i]) => h("tr", {}, h("td", {}, ad[i]), h("td", {}, olcuDeger(x, "MW", 1)))))))),
      not(`Türkiye'de satış ve uzlaştırma hâlâ saatliktir. 15 dakikalık uzlaştırmaya geçilirse yükü saat içinde pahalı çeyreğe kaydırmak bu dönemde yaklaşık ${birimli(r.kazanc15_tl, "TL")} kazandırır (çeyrek fiyatları komşu saatlerden kestirildi).`), h("button", { onclick: indir }, "Excel tablosu yaz"));
  }, (e) => yer.replaceChildren(h("p", { class: "bilgi hata" }, e.message)));
  return kart("15 dakikalık üretim programı", u.sayiAlani({ ad: "Ünite yükü dakikada en çok", birim: "%", carpan: 0.01, alt: 0.1, ust: 100, deger: rampa, yaz: (x) => { if (x === null) delete a.rampa_orani; else a.rampa_orani = x; setTimeout(u.ciz, 0); } }), yer);
}
function denemeGorunumu(d) {
  const o = d.ozet, a = d.ayrinti, fark = o.yenilenen.gelir_tl - o.sabit.gelir_tl, acik = o.bilen.gelir_tl - o.sabit.gelir_tl, n = d.gunler.length, hizli = d.gunler.reduce((x, g) => x + g.sonuc.yenilenen.hizli_saat, 0), saat = Array.from({ length: 24 }, (_, k) => ss(k)), yz = (x) => `${x < 0 ? "-" : ""}%${sayi(Math.abs(100 * x), 1)}`;
  const ucu = (k, ek) => [{ ad: "Sabah planı", renk: RENK.soluk, veri: a.sabit[k] }, { ad: "Yenilenen", renk: RENK.mavi, veri: a.yenilenen[k] }, ...(ek ? [{ ad: "Satılan", renk: RENK.turuncu, veri: a.satilan }] : [])];
  return [h("section", { class: "kart" }, h("h2", {}, "Planı gün içinde yenilemek ne kazandırır?"), h("p", { class: fark > 0 ? "bilgi iyi" : "bilgi" }, `${n} uydurma günün ortalamasında gelir ${fark >= 0 ? "günde" : "günde eksi"} ${birimli(Math.abs(fark), "TL")} (${yz(fark / o.sabit.gelir_tl)}) ${fark >= 0 ? "arttı" : "azaldı"}. ${n} günün ${d.kazanan_gun} gününde yenilenen plan öndeydi.`),
      hizli > 0 && h("p", { class: "bilgi" }, `Yenilenen planda ${n} günün ${hizli} saatinde debi, izin verilenden hızlı değişti: o saatte su yetmedi veya göl doldu.`),
      h("div", { class: "olculer" }, olcu("Sabah planı", ...birimIkili(o.sabit.gelir_tl, "TL")), olcu("Yenilenen plan", ...birimIkili(o.yenilenen.gelir_tl, "TL")), olcu("Geleceği bilen plan", ...birimIkili(o.bilen.gelir_tl, "TL")), acik > 0 && olcu("Kapatılan fark", yz(Math.max(0, fark) / acik))),
      not("Tutarlar bugünün gelirini ve göldeki suyun yarın getireceğini birlikte içerir. Geleceği bilen plan yaklaşık üst sınırdır." + (n < (ayar().deneme_gunu ?? 5) ? ` Bu santral zor çözüldüğü için süre dolunca ${n} günde duruldu.` : ""))),
    h("div", { class: "ikili" }, kart(null, cubuk({ baslik: "Gün gün kazanç", birim: "bin TL, sabah planına göre", etiketler: d.gunler.map((_, i) => String(i + 1)), basamak: 1, seriler: [{ ad: "Yenilenen", renk: RENK.mavi, veri: d.gunler.map((g) => (g.sonuc.yenilenen.toplam_tl - g.sonuc.sabit.toplam_tl) / 1e3) }, { ad: "Geleceği bilen", renk: RENK.soluk, veri: d.gunler.map((g) => (g.sonuc.bilen.toplam_tl - g.sonuc.sabit.toplam_tl) / 1e3) }] })),
      kart("1. günde alınan kararlar", h("div", { class: "tablo uzun" }, h("table", {}, h("thead", {}, h("tr", {}, ["Saat", "Neden yenilendi", "Akış m³/s", "Karar"].map((x) => h("th", {}, basligi(x))))), h("tbody", {}, d.kayit.map((k) => h("tr", {}, h("td", {}, ss(k.saat)), h("td", { style: "text-align:left;white-space:normal" }, k.neden), h("td", {}, debiYaz(k.akis)), h("td", {}, k.unite ? `${k.unite} ünite, ${debiYaz(k.debi)} ${birimi("m³/s")}` : "dur")))))))),
    kart("1. gün: plan ve gerçekleşen", zamanGrafikleri(saat, [{ ad: "PTF", birim: "TL/MWh", basamak: 0, boy: 120, seriler: [{ ad: "Tahmin", renk: RENK.soluk, veri: a.fiyat_tahmin }, { ad: "Gerçek", renk: RENK.koyu, veri: a.fiyat }] }, { ad: "Gelen su", birim: "m³/s", boy: 110, seriler: [{ ad: "Tahmin", renk: RENK.soluk, veri: a.akis_tahmin }, { ad: "Gerçek", renk: RENK.mavi, veri: a.akis }] }, { ad: "Üretim", birim: "MW", boy: 140, seriler: ucu("guc", true) }, { ad: "Göl hacmi", birim: "hm³", basamak: 2, boy: 110, seriler: ucu("hacim") }]).el)];
}
