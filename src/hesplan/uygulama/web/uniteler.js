// Birbirinden farklı üniteler: tek tek giriş ve sonuç ekranındaki ünite tablosu. Kurallar: docs/kararlar/0033-farkli-uniteler.md
import { debiYaz, not } from "./ekranlar.js";
import { h, sayi } from "./grafik.js";
import { birimli, birimi, basligi, olcuDeger } from "./olcu.js";

let u;
export const bagla = (uygulama) => { u = uygulama; };
const DURUM = { hazir: "Çalışabilir", bakim: "Bakımda", ariza: "Arızalı" };
const metin = (x) => String(+x.toPrecision(10)).replace(".", ",");
const enIyi = (x) => x.performans ? Math.max(...x.performans.verim.flat()) : x.verim;
const acik = new Set();  // açık duran ünite kartları

// Santralin debisi ve verimi ünitelerden gelir; motor da aynı toplamı arar
export function topla(t) {
  const l = t.makine.uniteler;
  t.turbin_maks_m3s = l.reduce((a, x) => a + x.debi_maks_m3s, 0);
  t.verim = l.reduce((a, x) => a + x.debi_maks_m3s * enIyi(x) * (x.jenerator_verimi ?? 1), 0) / t.turbin_maks_m3s;
}
// Türbin debisini değiştirir. Farklı ünitelerin hepsi aynı oranda büyür veya küçülür (motorda uniteler.olceklenmis)
export function debiVer(t, q) {
  const l = t.makine?.uniteler, k = q / t.turbin_maks_m3s;
  if (!l) { t.turbin_maks_m3s = q; return; }
  for (const x of l) {
    for (const a of ["debi_maks_m3s", "debi_min_m3s", "etiket_mw"]) if (x[a] != null) x[a] *= k;
    if (x.yasak_bolgeler) x.yasak_bolgeler = x.yasak_bolgeler.map((b) => b.map((y) => y * k));
    if (x.performans) x.performans.debi_m3s = x.performans.debi_m3s.map((y) => y * k);
  }
  topla(t);
}
export function ayir(t) {
  const m = t.makine, n = m.unite_sayisi ?? 1, q = t.turbin_maks_m3s / n;
  m.uniteler = Array.from({ length: n }, (_, i) => ({
    kimlik: `U${i + 1}`, turbin_tipi: m.turbin_tipi ?? "francis", debi_maks_m3s: q, verim: t.verim,
    // En az yükü 0 olan modelde ünite su geçirmeden açık sayılabiliyordu; tek tek yazılan ünitede debi pozitif olmalı
    ...(m.en_az_debi_orani ? { debi_min_m3s: q * m.en_az_debi_orani } : {}), ...(m.verim_egrisi ? { verim_egrisi: m.verim_egrisi } : {}), ...(m.jet_sayisi ? { jet_sayisi: m.jet_sayisi } : {}),
    en_az_calisma_saat: m.en_az_calisma_saat ?? 3, en_az_durus_saat: m.en_az_durus_saat ?? 1, start_gideri_tl: m.start_gideri_tl ?? 0,
    ...(i < (m.bastaki_unite ?? 0) ? { baslangicta_calisiyor: true } : {}),
  }));
  delete m.bastaki_unite; topla(t);
}
function birlestir(t) {
  const m = t.makine, l = m.uniteler, x = l[0];
  Object.assign(m, { unite_sayisi: l.length, turbin_tipi: x.performans ? "francis" : x.turbin_tipi ?? "francis", en_az_calisma_saat: x.en_az_calisma_saat ?? 3, en_az_durus_saat: x.en_az_durus_saat ?? 1, start_gideri_tl: x.start_gideri_tl ?? 0 });
  if (x.debi_min_m3s) m.en_az_debi_orani = +(x.debi_min_m3s / x.debi_maks_m3s).toPrecision(6); else delete m.en_az_debi_orani;
  if (m.turbin_tipi === "ozel") m.verim_egrisi = x.verim_egrisi; else delete m.verim_egrisi;
  if (x.jet_sayisi) m.jet_sayisi = x.jet_sayisi; else delete m.jet_sayisi;
  delete m.uniteler;
}
// Eş ünite alanlarının yerine, bu değerlerin nereden geldiğini söyler
export const kaynagi = (t, dugme = true) => h("div", {}, not(`${t.makine.uniteler.length} ünite tek tek yazıldı. Türbin debisi (${debiYaz(t.turbin_maks_m3s)} ${birimi("m³/s")}) ve ortalama verim (%${sayi(100 * t.verim, 1)}) ünitelerden gelir.`),
  dugme && h("button", { class: "sade", onclick: () => u.git("turbin") }, "Üniteleri düzenle"));

function secim(ad, kimlik, deger, secenekler, yaz) {
  const k = h("select", { id: kimlik }, secenekler.map(([v, a]) => h("option", { value: v, selected: v === deger }, a)));
  k.addEventListener("change", () => { u.degistir(() => yaz(k.value)); u.ciz(); });
  return h("div", { class: "alan genis" }, h("label", { for: kimlik }, ad), k);
}
// Boşlukla ayrılmış sayılar; hatalıysa null
function sayilar(satir) { const l = satir.trim().split(/[\s;]+/).map(u.sayiOku); return l.length && !l.some(Number.isNaN) ? l : null; }
function yaziAlani(ad, kimlik, deger, satir, oku, yaz, uyari, ipucu) {
  const k = h("textarea", { id: kimlik, rows: satir, spellcheck: "false" }, deger);
  k.addEventListener("change", () => {
    const x = k.value.trim() ? oku(k.value) : null;
    if (x === undefined) return u.bildir(uyari, true);
    u.degistir(() => yaz(x)); u.ciz();
  });
  return h("div", { class: "alan genis", title: ipucu }, h("label", { for: kimlik }, ad), k);
}
const bolgeOku = (m) => { const l = m.split(/[;\n]+/).filter((x) => x.trim()).map((x) => x.split(/\s*[-–]\s*/).map((v) => u.sayiOku(v.trim()))); return l.every((x) => x.length === 2 && !x.some(Number.isNaN)) ? l : undefined; };
function tabloOku(m) {
  const l = m.trim().split("\n").map(sayilar);
  if (l.length < 3 || l.some((x) => !x) || l.slice(1).some((x) => x.length !== l[0].length + 1)) return undefined;
  return { debi_m3s: l[0], dusu_m: l.slice(1).map((x) => x[0]), verim: l.slice(1).map((x) => x.slice(1).map((v) => +(v / 100).toPrecision(10))) };
}
const tabloYaz = (p) => p ? [p.debi_m3s.map(metin).join("  "), ...p.dusu_m.map((d, i) => [d, ...p.verim[i].map((v) => 100 * v)].map(metin).join("  "))].join("\n") : "";
const egriOku = (m) => { const l = m.trim().split("\n").map(sayilar); return l.every((x) => x?.length === 2) ? l.map((x) => x.map((v) => v / 100)) : undefined; };

function uniteKarti(t, x, i, ciz) {
  const l = t.makine.uniteler, on = `u${i + 1}`, kimlik = h("input", { id: `${on}-kimlik`, value: x.kimlik, maxlength: 30 });
  kimlik.addEventListener("change", () => { u.degistir(() => { x.kimlik = kimlik.value.trim() || x.kimlik; }); u.ciz(); });
  const alan = (k, ad, birim, varsayilan, ek = {}) => u.sayiAlani({ alt: 0, bos: varsayilan !== undefined, ...ek, ad, birim, onEk: on, deger: x[k] ?? varsayilan, yaz: (v) => { if (v === null) delete x[k]; else x[k] = v; topla(t); ciz(); } });
  const basta = h("input", { type: "checkbox", id: `${on}-basta`, checked: !!x.baslangicta_calisiyor, onchange: () => { u.degistir(() => { if (basta.checked) x.baslangicta_calisiyor = true; else delete x.baslangicta_calisiyor; }); ciz(); } });
  const tip = x.turbin_tipi ?? "francis", tipAdi = u.TURBINLER.find(([k]) => k === tip)[1], kart = h("details", { class: "unite", open: acik.has(i) },
    h("summary", {}, h("b", {}, x.kimlik), h("span", {}, `${x.performans ? "Performans tablosu" : tipAdi}, ${debiYaz(x.debi_maks_m3s)} ${birimi("m³/s")}`), h("span", { class: "unite-mw" }, ""), h("span", { class: `etiket ${(x.durum ?? "hazir") === "hazir" ? "olcum" : "varsayim"}` }, DURUM[x.durum ?? "hazir"])),
    h("div", { class: "izgara" },
      h("div", {}, h("div", { class: "alan genis" }, h("label", { for: `${on}-kimlik` }, "Ünite adı"), kimlik),
        secim("Durum", `${on}-durum`, x.durum ?? "hazir", Object.entries(DURUM), (v) => { if (v === "hazir") delete x.durum; else { x.durum = v; delete x.baslangicta_calisiyor; } }),
        alan("debi_maks_m3s", "En çok debi", "m³/s", undefined, { alt: 0.001 }), alan("debi_min_m3s", "En az debi", "m³/s", null, { ipucu: "Boş bırakılırsa türbin tipinin en az yükü kullanılır." }),
        alan("etiket_mw", "Etiket gücü", "MW", null, { alt: 0.001, ipucu: "Jeneratörün verebileceği en büyük güç. Yazılırsa üretimi sınırlar." }),
        alan("dusu_min_m", "En az net düşü", "m", null, { alt: 0.01 }), alan("dusu_maks_m", "En çok net düşü", "m", null, { alt: 0.01 }),
        yaziAlani("Yasak debiler, m³/s", `${on}-yasak`, (x.yasak_bolgeler ?? []).map((b) => b.map(metin).join("-")).join("; "), 1, bolgeOku, (v) => { if (v) x.yasak_bolgeler = v; else delete x.yasak_bolgeler; }, "Yasak debiler değişmedi: 4,5-6 gibi yazın, birden çoksa noktalı virgülle ayırın.", "Titreşim gibi nedenlerle sürekli çalışılmayan aralıklar. Program bunları hesaplamaz, siz yazarsınız.")),
      h("div", {}, !x.performans && secim("Türbin tipi", `${on}-tip`, tip, u.TURBINLER.filter(([k]) => k), (v) => { x.turbin_tipi = v; delete x.debi_min_m3s; delete x.jet_sayisi; if (v === "ozel") x.verim_egrisi ??= [[0.4, 0.75], [0.6, 0.86], [0.8, 0.9], [1, 0.88]]; else delete x.verim_egrisi; }),
        !x.performans && alan("verim", "En yüksek verim", "%", undefined, { carpan: 0.01, alt: 0.1, ust: 100 }),
        !x.performans && tip === "pelton" && alan("jet_sayisi", "Jet sayısı", "adet", 2, { alt: 1, ust: 6, tam: true }),
        !x.performans && tip === "ozel" && yaziAlani("Yük % ve verim %, her satıra bir nokta", `${on}-egri`, x.verim_egrisi.map((n) => n.map((v) => metin(100 * v)).join("  ")).join("\n"), 4, egriOku, (v) => { if (v) x.verim_egrisi = v; }, "Verim eğrisi değişmedi: her satıra yük ve verim yüzdesi yazın, örneğin 80 90."),
        alan("jenerator_verimi", "Jeneratör ve trafo verimi", "%", 1, { carpan: 0.01, alt: 0.1, ust: 100, ipucu: "En yüksek verim jeneratörü de kapsıyorsa %100 kalsın." }), alan("iletim_kaybi_orani", "İletim kaybı", "%", null, { carpan: 0.01, ust: 99, ipucu: "Boş bırakılırsa santralin iletim kaybı kullanılır." }),
        yaziAlani("Performans tablosu (varsa)", `${on}-tablo`, tabloYaz(x.performans), 4, tabloOku, (v) => { if (v) { x.performans = v; delete x.verim; delete x.verim_egrisi; if (x.turbin_tipi === "ozel") x.turbin_tipi = "francis"; } else if (x.performans) { x.verim = enIyi(x); delete x.performans; } topla(t); },
          "Tablo değişmedi: ilk satıra en az iki debi, sonraki satırlara düşü ve her debi için verim yüzdesi yazın.", "İlk satır debiler (m³/s). Sonraki her satır: net düşü (m), sonra o debilerdeki türbin verimi (%). Kullanım izniniz olan veya sentetik veri girin.")),
      h("div", {}, alan("en_az_calisma_saat", "Açılınca en az çalışma", "saat", 3), alan("en_az_durus_saat", "Durunca en az bekleme", "saat", 1), alan("start_gideri_tl", "Bir açılışın gideri", "TL", 0), alan("durdurma_gideri_tl", "Bir durdurmanın gideri", "TL", 0),
        (x.durum ?? "hazir") === "hazir" && h("label", { class: "kutu" }, basta, "Dönem başında çalışıyor"),
        l.length > 1 && h("button", { class: "sade", onclick: () => { u.degistir(() => { l.splice(i, 1); topla(t); }); acik.clear(); u.ciz(); } }, `${x.kimlik} ünitesini sil`))));
  kart.addEventListener("toggle", () => { if (kart.open) acik.add(i); else acik.delete(i); });
  return kart;
}
// Türbin ekranındaki kart. ciz: hesaplanan güç ve verim çizimini yeniler
export function girisKarti(t, sonuc, ciz) {
  const l = t.makine.uniteler;
  return h("section", { class: "kart", id: "farkli-uniteler" }, h("h2", {}, "Üniteler"),
    not("Her ünitenin kendi değerleri vardır. Toplam debi, çalışan ünitelere en çok gücü verecek biçimde bölünür. Performans tablosu yazılmazsa tipik verim eğrisi kullanılır; gerçek cihazla doğrulanmış değildir."),
    l.map((x, i) => uniteKarti(t, x, i, ciz)),
    h("div", { class: "ust" }, l.length < 12 && h("button", { onclick: () => {
      const adlar = new Set(l.map((x) => x.kimlik)); let n = l.length + 1; while (adlar.has(`U${n}`)) n++;
      u.degistir(() => { l.push({ ...JSON.parse(JSON.stringify(l.at(-1))), kimlik: `U${n}` }); delete l.at(-1).baslangicta_calisiyor; topla(t); }); acik.clear(); acik.add(l.length - 1); u.ciz();
    } }, "Ünite ekle"),
    h("button", { class: "sade", onclick: async () => { if (await u.soru("Eş ünitelere dönülsün mü?", "Bütün üniteler ilk ünitenin tipini ve kurallarını alır, toplam debiyi eşit paylaşır. Geri al düğmesiyle dönebilirsiniz.", [["Vazgeç", false], ["Eş ünitelere dön", true, true]])) { u.degistir(() => birlestir(t)); u.ciz(); } } }, "Eş ünitelere dön")),
    sonuc);
}
// Motorun bulduğu ünite güçleri; kart yeniden çizilmez, yazılan kutu yerinde kalır
export const gucleriYaz = (l) => document.querySelectorAll("#farkli-uniteler .unite-mw").forEach((e, i) => { e.textContent = l[i] ? `${birimli(l[i].etiket_mw, "MW", 2)}` : ""; });
// Sonuç ekranı: seçili saatte her ünitenin durumu
export function saatTablosu(s, i) {
  if (!s.unite_debi) return null;
  const q = s.unite_debi[i], p = s.unite_guc[i], calisan = q.map((x) => x > 0), top = (d) => d.reduce((a, b) => a + b, 0);
  return h("div", { class: "tablo" }, h("table", { class: "uniteler" }, h("thead", {}, h("tr", {}, ["Ünite", "Durum", "Debi m³/s", "Şebekeye MW", "Jeneratör sınırı MW"].map((x) => h("th", {}, basligi(x))))),
    h("tbody", {}, s.unite_adlari.map((ad, j) => h("tr", {}, h("td", {}, ad), h("td", {}, calisan[j] ? "Çalışıyor" : "Duruyor"), h("td", {}, olcuDeger(q[j], "m³/s", 2)), h("td", {}, olcuDeger(p[j], "MW", 2)), h("td", {}, olcuDeger(s.unite_etiket_mw[j], "MW", 2)))),
      h("tr", {}, h("td", {}, h("b", {}, "Toplam")), h("td", {}, `${calisan.filter(Boolean).length} ünite`), h("td", {}, olcuDeger(top(q), "m³/s", 2)), h("td", {}, olcuDeger(top(p), "MW", 2)), h("td", {}, olcuDeger(top(s.unite_etiket_mw), "MW", 2))))),
    h("p", { class: "not" }, "Jeneratör sınırlarının toplamı, santralin anma gücünden büyük olabilir: bütün üniteler birlikte çalışınca ortak boruda kayıp artar."));
}
// Seçili saatteki açma ve durdurma giderleri, TL
export const gider = (makine, s, i) => makine.uniteler.reduce((a, x, j) => { const once = i ? s.unite_debi[i - 1][j] > 0 : !!x.baslangicta_calisiyor, simdi = s.unite_debi[i][j] > 0; return a + (once === simdi ? 0 : simdi ? x.start_gideri_tl ?? 0 : x.durdurma_gideri_tl ?? 0); }, 0);
