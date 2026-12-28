// Üç panelli kabuk: solda proje ağacı, üstte proje ve hesap çubuğu, sağda model denetimi.
// Ekranların içini çizmez, sonuç üretmez. Kurallar: docs/kararlar/0028-uc-panelli-arayuz.md
import { YOLLAR, AYNI_EKRAN, EKRANLAR, ESKI_ADLAR, OZETLER, yol } from "./baslangic.js";
import { akisiYaz, bilgi, guc, netGuc, not, sonFizibilite, tesis, yazildi } from "./ekranlar.js";
import { formulSekmesi } from "./formul.js";
import { h, sayi } from "./grafik.js";
import { yenile as gunlukCiz } from "./gunluk.js";
import { aracCiz, ekranEngeli } from "./komutlar.js";
import { ikon } from "./ikon.js";
import { acikMi, dizi, durum, DURUM_ADI } from "./temel.js";
import { kaynagi } from "./uniteler.js";
import { birimli } from "./olcu.js";

let u;
const $ = (secici) => document.querySelector(secici);
const DAR = matchMedia("(max-width: 1399px)");  // bu genişliğin altında sağ panel çekmece olur

// Bütün ekranlar buradadır, veri girişinin sırasıyla. ek: ayrıntı isteyenin açtığı ekranlar; kip: bir ekranın ayrı satırı olmayan öbür hâli
export const AGAC = [
  { id: "proje", ad: "Proje", simge: "genel", ekranlar: ["genel", "temel", "harita", "ag", "denetci"], ek: ["gecmis", "ayarlar", "kilavuz"] },
  { id: "su", ad: "Su", simge: "hidroloji", ekranlar: ["hidroloji", "yagmur"], ek: ["mevsim", "yagisakis", "suozellik"] },
  { id: "model", ad: "Santral", simge: "baraj", ekranlar: ["baraj", "suyolu", "turbin", "sebeke"], ek: ["turbinsecim", "kotlar", "govde", "taskin", "denge", "turbinici", "dinamik"] },
  { id: "piyasa", ad: "Piyasa", simge: "piyasa", ekranlar: ["piyasa", "ptf"], ek: ["karne", "teklif", "gip", "takip"] },
  { id: "ekonomi", ad: "Para ve izin", simge: "finans", ekranlar: ["fizibilite", "tasarim", "izin"], ek: ["finans", "ekonomi"] },
  { id: "plan", ad: "Üretim planı", simge: "takvim", ekranlar: ["takvim", "grafikler", "gunici"], kip: ["optimizasyon"], ek: ["sudegeri", "fiyatriski", "veri", "sonuc"] },
  { id: "senaryo", ad: "Senaryolar", simge: "kiyas", ekranlar: ["senaryolar", "kiyas"], ek: ["tarama", "kosular"] },
  { id: "isletme", ad: "İşletme", simge: "gunici", ekranlar: ["bugun", "scada"], ek: ["bakim"] },
];
export const grupEkranlari = (g) => [...g.ekranlar, ...(g.kip ?? []), ...g.ek];
const grupBul = (ekran) => AGAC.find((g) => grupEkranlari(g).includes(ekran));
const sonKip = {};  // satır, ekranın en son açık olan hâline döner
const acik = new Set(["proje", "su", "model", "piyasa"]), ekAcik = new Set();
let sonGorunum = null, arama = "", panelAcik = null, panelEni = 330, sekme = "denetim";

export function bagla(uygulama) {
  u = uygulama;
  $("#yol-sec").addEventListener("change", (o) => { const y = o.target.value; u.degistir((p) => { p.yol = y; }); u.git(u.gorunum() === "temel" ? "temel" : "genel"); });
  $("#hesap-sec").addEventListener("change", (o) => u.hesapSec(o.target.value));
  $("#santral-sec").addEventListener("change", (o) => u.santralSec(+o.target.value));
  $("#senaryo-sec").addEventListener("change", (o) => { try { u.senaryoyaGec(o.target.value); } catch (e) { u.bildir(e.message, true); } });
  $("#panel-dugme").addEventListener("click", () => { panelAcik = !panelGorunur(); panelCiz(); if (panelAcik) $("#panel [role=tab][aria-selected=true]")?.focus(); });
  DAR.addEventListener("change", () => { panelAcik = null; panelCiz(); });
  addEventListener("keydown", (o) => { if (o.key === "Escape" && DAR.matches && panelGorunur() && !$("dialog").open) { panelAcik = false; panelCiz(); $("#panel-dugme").focus(); } });
  const kulp = $("#panel-kulp"), en = (x) => { panelEni = Math.round(Math.min(520, Math.max(270, x))); enYaz(); };
  kulp.addEventListener("keydown", (o) => { const d = { ArrowLeft: 20, ArrowRight: -20 }[o.key]; if (d) { o.preventDefault(); en(panelEni + d); } });
  kulp.addEventListener("pointerdown", (o) => { kulp.setPointerCapture(o.pointerId); o.preventDefault(); });
  kulp.addEventListener("pointermove", (o) => { if (kulp.hasPointerCapture(o.pointerId)) en(innerWidth - o.clientX); });
}
function enYaz() {
  $("#panel").style.width = `${panelEni}px`;
  for (const [k, v] of [["valuenow", panelEni], ["valuemin", 270], ["valuemax", 520]]) $("#panel-kulp").setAttribute("aria-" + k, v);
}

// ---- Sol ağaç ----
// Veri ekranlarında sıra numarası ve durum işareti durur; ikisini de kabuk.css çizer
function yaprak(ekran, simdi) {
  const no = dizi().indexOf(ekran), d = no >= 0 && durum(ekran);
  const engel = ekranEngeli(ekran);
  return h("li", {}, h("button", { class: "yaprak", "data-ekran": ekran, "aria-current": ekran === (AYNI_EKRAN[simdi] ?? simdi) ? "page" : null, disabled: !!engel, title: engel ?? (d ? DURUM_ADI[d] : null), "data-no": no >= 0 ? no + 1 : null, "data-durum": d || null, onclick: () => u.git(sonKip[ekran] ?? ekran) }, EKRANLAR[ekran]));
}
export function agacCiz() {
  const simdi = u.gorunum(), p = u.proje(), aktif = grupBul(simdi), nav = $("#govde > nav");
  sonKip[AYNI_EKRAN[simdi] ?? simdi] = simdi;
  if (sonGorunum !== simdi) { sonGorunum = simdi; if (aktif) { acik.add(aktif.id); if (aktif.ek.includes(simdi)) ekAcik.add(aktif.id); } }
  const kucuk = (x) => x.toLocaleLowerCase("tr"), aranan = kucuk(arama.trim()), uygun = (g, ad) => !aranan || kucuk(ad).includes(aranan) || kucuk(g.ad).includes(aranan);
  const gruplar = AGAC.map((g) => {
    const [ekranlar, ek] = [g.ekranlar, g.ek].map((l) => l.filter((e) => [e, ...(g.kip ?? []).filter((x) => AYNI_EKRAN[x] === e)].some((x) => uygun(g, `${EKRANLAR[x]} ${ESKI_ADLAR[x] ?? ""}`))));
    if (!ekranlar.length && !ek.length) return null;
    const grupAcik = !!aranan || acik.has(g.id), [metin, tamam] = p.taslak && g.id !== "piyasa" ? [] : OZETLER[g.id]?.() ?? [], ekGoster = !!aranan || ekAcik.has(g.id);
    const hepsi = () => [...ekranlar.map((e) => yaprak(e, simdi)), ek.length > 0 && !aranan && h("li", {}, h("button", { class: "ek-ac", "data-ek": g.id, "aria-expanded": String(ekGoster), onclick: () => { if (ekGoster) ekAcik.delete(g.id); else ekAcik.add(g.id); agacCiz(); $(`[data-ek=${g.id}]`)?.focus(); } }, `İsteğe bağlı (${ek.length})`)), ...(ekGoster ? ek.map((e) => yaprak(e, simdi)) : [])];
    const yapraklar = () => {
      if (g.id !== "model" || p.taslak) return hepsi();
      // Her santral bir daldır; ekranlar yalnız seçili santralin altında açılır
      return [...p.santraller.map((s, i) => h("li", {}, h("button", { class: "dal", "aria-expanded": String(i === u.secili()), onclick: () => u.santralSec(i) }, s.ad), i === u.secili() && h("ul", {}, hepsi()))),
        !aranan && h("li", {}, h("button", { class: "yaprak ek", onclick: () => u.santralEkle() }, "En alta santral ekle")), !aranan && p.santraller.length > 1 && h("li", {}, h("button", { class: "yaprak ek", onclick: () => u.santralSil() }, "Bu santrali sil"))];
    };
    return h("li", { class: "grup" + (g === aktif ? " aktif" : "") }, h("button", { class: "grup-adi", "aria-expanded": String(grupAcik), onclick: () => { if (acik.has(g.id)) acik.delete(g.id); else acik.add(g.id); agacCiz(); $(`[data-grup=${g.id}]`)?.focus(); }, "data-grup": g.id }, ikon(g.simge), h("span", {}, h("b", {}, g.ad), metin && h("small", { class: tamam === false ? "eksik" : null }, metin))),
      grupAcik && h("ul", {}, yapraklar()));
  }).filter(Boolean);
  let kutu = $("#agac-ara");
  if (!kutu) {
    kutu = h("input", { id: "agac-ara", type: "search", placeholder: "Ekran ara", "aria-label": "Ekran ara", oninput: () => { arama = kutu.value; agacCiz(); } });
    nav.prepend(kutu, h("ul", { class: "agac" }));
    nav.addEventListener("keydown", (o) => {  // oklarla satırlar arasında gezinme
      const yon = { ArrowDown: 1, ArrowUp: -1 }[o.key]; if (!yon) return;
      const l = [kutu, ...nav.querySelectorAll(".agac button:not(:disabled)")], k = l[l.indexOf(document.activeElement) + yon];
      if (k) { o.preventDefault(); k.focus(); }
    });
  }
  if (document.activeElement !== kutu) kutu.value = arama;
  const liste = nav.querySelector(".agac"), kaydir = liste.scrollTop;
  liste.replaceChildren(...(gruplar.length ? gruplar : [h("li", { class: "not" }, "Bu adda ekran yok.")]));
  liste.scrollTop = kaydir;
  cubukCiz(p);
  $("#bilgi-satiri").hidden = simdi === "baslangic";
  isAkisiCiz(); gostergeCiz(); aracCiz(); gunlukCiz();
}

// ---- Ana göstergeler ----
// Yalnız güncel hesapların değeri yazılır; hesaplanmamış değer çizgi olarak görünür ve kendi ekranını açar
function gostergeCiz() {
  const p = u.proje(), i = u.secili(), s = p.santraller[i], plan = p.taslak ? null : u.sonPlan(), f = p.taslak ? null : sonFizibilite(i), r = s.rezervuar, mn = (x) => `${birimli(x / 1e6, "mn TL", Math.abs(x) < 1e8 ? 1 : 0)}`;
  const sure = plan && (plan.gunler.length === 1 ? "24 saat" : `${plan.gunler.length} gün`), yok = "–";
  const kutular = p.taslak ? [] : [
    ["Kurulu güç", `${birimli(guc(s), "MW", guc(s) < 10 ? 2 : 1)}`, "turbin"],
    ["Göl", `%${sayi(100 * (plan ? plan.gunler.at(-1).son_hacim_hm3 : r.baslangic_hm3) / r.maks_hm3)} ${plan ? "dönem sonu" : "başta"}`, "kotlar"],
    [sure ? `Üretim, ${sure}` : "Plan üretimi", plan ? `${sayi(plan.sonuc.ozet.enerji_mwh)} MWh` : yok, "takvim"],
    [sure ? `Gelir, ${sure}` : "Plan geliri", plan ? mn(plan.sonuc.ozet.gelir_tl) : yok, "takvim"],
    ["Yıllık üretim", f ? `${sayi(f.enerji_mwh / 1000, 1)} GWh` : yok, "fizibilite"],
    ["NPV", f ? mn(f.ekonomi.npv_tl) : yok, "fizibilite"],
  ];
  $("#gostergeler").replaceChildren(...kutular.map(([ad, deger, ekran]) => h("button", { title: `${EKRANLAR[ekran]} ekranını aç`, "data-gosterge": ad, onclick: () => u.git(ekran) }, h("span", {}, ad), h("b", {}, deger))));
}

// Görev odaklı kısayollar: mevcut ekranlara gider, proje girdisini veya hesap türünü değiştirmez.
const IS_AKISLARI = {
  islet: [["temel", "Tesisi tanımla"], ["hidroloji", "Su verisini hazırla"], ["ptf", "Fiyatı incele"], ["takvim", "Üretimi planla"], ["senaryolar", "Alternatifleri incele"]],
  kur: [["harita", "Sahayı incele"], ["temel", "Yatırımı tanımla"], ["tasarim", "Boyutlandır"], ["fizibilite", "Kârlılığı incele"], ["finans", "Finansmanı incele"]],
};
let akisImzasi = null;
function isAkisiCiz() {
  const hedef = $("#is-akisi"), simdi = u.gorunum(), tur = yol();
  if (simdi === "baslangic") return;
  const adimlar = IS_AKISLARI[tur] ?? IS_AKISLARI.islet;
  const imza = JSON.stringify([tur, simdi, adimlar.map(([ekran]) => acikMi(ekran))]);
  if (imza === akisImzasi) return;
  akisImzasi = imza;
  const odak = hedef.contains(document.activeElement) ? document.activeElement.dataset.akIs : null;
  hedef.replaceChildren(
    h("span", { class: "akis-etiket" }, tur === "kur" ? "Yatırım çalışması" : "İşletme çalışması"),
    h("div", { class: "akis-adimlar" }, adimlar.map(([ekran, ad]) => {
      const engel = !acikMi(ekran);
      return h("button", { type: "button", class: "akis-adim", "data-ak-is": ekran, disabled: engel,
        "aria-current": simdi === ekran ? "page" : null, title: engel ? "Önce santralin temel bilgilerini tamamlayın" : EKRANLAR[ekran],
        onclick: () => u.git(ekran) }, ad);
    }))
  );
  if (odak) hedef.querySelector(`[data-ak-is="${odak}"]:not(:disabled)`)?.focus({ preventScroll: true });
}

// ---- Üst çubuk ----
const secenekler = (sec, liste, deger) => { sec.replaceChildren(...liste.map(([v, ad]) => h("option", { value: v }, ad))); sec.value = deger; };
function cubukCiz(p) {
  secenekler($("#yol-sec"), Object.entries(YOLLAR).map(([k, y]) => [k, y.ad]), yol());
  secenekler($("#hesap-sec"), Object.entries(u.HESAPLAR), u.hesapTuru());
  secenekler($("#santral-sec"), p.santraller.map((s, i) => [i, `${i + 1}. ${s.ad}`]), u.secili());
  $("#santral-kutu").hidden = p.santraller.length < 2;
  secenekler($("#senaryo-sec"), p.senaryolar.map((s) => { const l = p.calismalar.filter((c) => c.senaryo === s.id); return [s.id, s.ad + (l.length && !l.some(u.guncelMi) ? " (eski sonuç)" : "")]; }), p.senaryo);
}

// ---- Sağ panel ----
const panelGorunur = () => u.gorunum() !== "baslangic" && !u.proje().taslak && (panelAcik ?? (!DAR.matches && u.gorunum() !== "harita"));
const DURUM = { gecti: ["✓", "Geçti"], kaldi: ["✕", "Kaldı"], belirsiz: ["?", "Belirsiz"], bilgi: ["i", "Bilgi"] };
const SONUC = { yok: ["Hesaplanmadı", ""], suruyor: ["Hesaplanıyor", "mavi"], hata: ["Çözülemedi", "kotu"], eski: ["Güncelliğini yitirdi", ""], guncel: ["Güncel", "iyi"] };
// Çok küçük farklar sıfır gibi görünmesin
const olculen = (x) => x === 0 ? "0" : Math.abs(x) < 0.001 ? "0,001'den küçük" : sayi(x, x < 1 ? 3 : 2);

function denetimSekmesi() {
  const s = u.sonuc(), [ad, sinif] = SONUC[s.durum], d = s.veri?.denetim;
  const satir = (m) => h("li", { class: m.durum === "bilgi" ? "notr" : m.durum }, h("i", { "aria-hidden": "true" }, DURUM[m.durum][0]), h("div", {}, h("b", {}, m.ad), h("span", { class: "sonuc" }, DURUM[m.durum][1]), h("small", {}, m.aciklama + (m.deger === null ? "" : `. En büyük fark ${olculen(m.deger)}${m.birim === "%" ? "%" : ` ${m.birim}`}${m.tolerans ? `, sınır ${m.tolerans < 0.001 ? "0,000001" : sayi(m.tolerans)} ${m.birim}` : ""}`) + ".")));
  return [h("div", { class: "ust" }, h("h2", {}, "Model denetimi"), h("span", { class: `rozet ${sinif}`, id: "sonuc-durumu" }, ad)),
    s.ad && not(s.ad),
    s.durum === "hata" && h("p", { class: "bilgi hata" }, s.hata), s.durum === "eski" && bilgi(!s.neden || s.neden === "girdiler değişti" ? "Girdiler bu sonuçtan sonra değişti. Aşağıdaki denetim eski girdiler içindir." : `Bu sonuç güncel değil: ${s.neden}. Yeniden çözün.`),
    s.durum === "guncel" && s.degisen?.length > 0 && bilgi(`Çözümden sonra değişti: ${s.degisen.join(", ")}. Plan aynı kalır; yeni kayıt için yeniden çözün.`),
    s.durum === "yok" && not("Plan hesaplanınca su dengesi ve sınırlar burada denetlenir."),
    d && h("ul", { class: "denetim" }, d.maddeler.map(satir)), s.veri && !d && bilgi("Bu sonuç eski bir sürümle hesaplandı, denetimi yok. Yeniden çözün."),
    d && not("Bu denetim planın modele uyduğunu gösterir. Modelin gerçek santrale uyduğunu göstermez."),
    s.veri && kaynakListesi("Kullanılan veri", s.kaynaklar), (s.durum !== "guncel" || s.degisen?.includes("veri kaynağı")) && kaynakListesi("Sonraki hesabın verisi", u.veriKaynaklari()), s.veri && kunyeListesi(s)];
}
const kaynakListesi = (baslik, liste) => [h("h2", {}, baslik), h("ul", { class: "veri-kaynagi" }, liste.map(([tur, ad2, metin]) => h("li", {}, h("b", {}, ad2), h("span", { class: `etiket ${tur}` }, { olcum: "Ölçüm", tahmin: "Tahmin", varsayim: "Varsayım", sentetik: "Sentetik", girdi: "Girdi" }[tur]), h("small", {}, metin))))];
function ozellikSekmesi() {
  const p = u.proje(), i = u.secili(), s = p.santraller[i], st = s.santral, r = s.rezervuar, t = tesis(i), m = st.makine;
  // Alanlar projedeki değeri doğrudan değiştirir, ayrı kopya tutulmaz
  const alan = (o, k, ek, sonra) => u.sayiAlani({ alt: 0, onEk: "p", ...ek, deger: o[k], yaz: (x) => { if (x === null) delete o[k]; else o[k] = x; sonra?.(); setTimeout(u.ciz, 0); } });
  const oku = (ad, deger, ekran) => h("div", { class: "alan oku" }, h("span", {}, ad), h("b", {}, deger), h("button", { class: "sade", onclick: () => u.git(ekran) }, "Ekranı aç"));
  return [h("h2", {}, s.ad), not("Değer burada değişince modelde ve kendi ekranında da değişir."),
    ...(m?.uniteler ? [kaynagi(st)] : [alan(st, "turbin_maks_m3s", { ad: "En büyük türbin debisi", birim: "m³/s", alt: 0.001 }, () => yazildi(i, "debi_m3s")), alan(st, "verim", { ad: "En yüksek verim", birim: "%", carpan: 0.01, alt: 0.1, ust: 100 })]),
    alan(r, "min_hm3", { ad: "En az göl hacmi", birim: "hm³", ust: r.maks_hm3 }), alan(t, "can_orani", { ad: "Can suyu, ortalamanın", birim: "%", carpan: 0.01, ust: 100 }, () => akisiYaz(i)),
    ...(!m || m.uniteler ? [] : [alan(m, "unite_sayisi", { ad: "Ünite sayısı", birim: "adet", alt: 1, ust: 12, tam: true }), alan(m, "start_gideri_tl", { ad: "Bir açılışın gideri", birim: "TL", bos: true })]),
    h("h2", {}, "Hesaplanan"), oku("Hesaplanan en büyük güç", `${birimli(guc(s), "MW", 1)}`, "turbin"), oku("Hesaplanan en büyük net güç", `${birimli(netGuc(s), "MW", 1)}`, "sebeke"), t.etiket_mw && oku("Etiket gücü", `${birimli(t.etiket_mw, "MW", 1)}`, "turbin"), oku("Düşü", `${sayi(st.net_dusu_m, 1)} m`, "baraj"), oku("Dolu göl", `${birimli(r.maks_hm3, "hm³", 2)}`, "baraj"), oku("Boru", m?.boru_capi_m ? `${sayi(m.boru_capi_m, 2)} m çap` : "yazılmadı", "suyolu")];
}
function kunyeListesi(s) {
  const k = s.veri.kunye, satirlar = [["Çözüm yöntemi", s.veri.denetim?.yontem], ["Çözüldüğü zaman", s.zaman && new Date(s.zaman).toLocaleString("tr-TR")], ["Hesap motoru", k?.motor && `Sürüm ${k.motor.surum}, ${k.motor.cozucu}, kod izi ${k.motor.parmak_izi}`], ["Kaydın parmak izi", k?.ozet]].filter(([, x]) => x);
  return [h("h2", {}, "Hesabın künyesi"), h("ul", { class: "kunye", id: "kunye" }, satirlar.map(([ad, x]) => h("li", {}, h("b", {}, ad), h("small", {}, x))))];
}
const SEKMELER = { denetim: ["Denetim", denetimSekmesi], ozellik: ["Özellikler", ozellikSekmesi], formul: ["Formüller", formulSekmesi] };
export function panelCiz() {
  const panel = $("#panel"), gorunur = panelGorunur(), dugme = $("#panel-dugme");
  panel.hidden = !gorunur; $("#panel-kulp").hidden = !gorunur || DAR.matches;
  dugme.setAttribute("aria-expanded", String(gorunur)); enYaz();
  const s = u.gorunum() === "baslangic" || u.proje().taslak ? null : u.sonuc();
  $("#cozucu").textContent = s?.durum === "guncel" && s.veri.denetim ? `${s.veri.denetim.yontem}, ${sayi(s.veri.sure_s, 1)} sn` : "";
  dugme.dataset.durum = s?.veri?.denetim?.maddeler.some((m) => m.durum === "kaldi") || s?.durum === "hata" ? "kaldi" : s?.durum ?? "";
  if (!gorunur) return panel.replaceChildren();
  const odak = panel.contains(document.activeElement) && document.activeElement.id, kaydir = panel.scrollTop;
  const sec = (k, odakla) => { sekme = k; panelCiz(); if (odakla) $(`#ps-${k}`).focus(); }, adlar = Object.keys(SEKMELER);
  panel.replaceChildren(h("div", { role: "tablist", "aria-label": "Sağ panel" }, adlar.map((k, j) => h("button", { id: `ps-${k}`, role: "tab", "aria-selected": String(k === sekme), "aria-controls": "panel-ic", tabindex: k === sekme ? 0 : -1, onclick: () => sec(k), onkeydown: (o) => { const d = { ArrowRight: 1, ArrowLeft: -1 }[o.key]; if (d) sec(adlar[(j + d + adlar.length) % adlar.length], true); } }, SEKMELER[k][0])),
    h("button", { class: "kapat", "aria-label": "Sağ paneli kapat", onclick: () => { panelAcik = false; panelCiz(); dugme.focus(); } }, "✕")),
    h("div", { id: "panel-ic", role: "tabpanel", "aria-labelledby": `ps-${sekme}` }, ...SEKMELER[sekme][1]().flat(2).filter(Boolean)));
  panel.scrollTop = kaydir; if (odak) document.getElementById(odak)?.focus({ preventScroll: true });
}
