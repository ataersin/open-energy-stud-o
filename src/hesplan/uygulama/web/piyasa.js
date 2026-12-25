// Piyasa ekranı: EPİAŞ'tan GÖP, GİP ve dengeleme fiyatları, bugün ve yarın. Kurallar: docs/kararlar/0017-epias-ve-arayuz.md
import { cubuk, h, RENK, sayi, zamanGrafikleri } from "./grafik.js";
import { baslik, bilgi, kart, not, olcu, ort } from "./ekranlar.js";
import { dosyaDugmesi, gunEkle, tarihYaz } from "./ptf.js";
import { birimli, birimIkili } from "./olcu.js";

let u, gun = 7, calisan = null, oturum = null, sonAlma = 0, tahmin = null;
export const bagla = (uygulama) => { u = uygulama; };
const DONEM = [[3, "3 gün"], [7, "1 hafta"], [30, "1 ay"], [365, "1 yıl"]];
const SERI = [["ptf", "PTF"], ["yuk", "yük tahmini"], ["gip", "GİP fiyatı"], ["smf", "SMF"], ["gop_mwh", "GÖP miktarı"], ["gip_tl", "GİP hacmi"]];
const sayilar = (d) => d.filter((x) => x !== null && Number.isFinite(x)), ortalama = (d) => { const x = sayilar(d); return x.length ? ort(x) : null; };
const yaz = (x, b = 0) => x === null ? "yok" : sayi(x, b), saatler = Array.from({ length: 24 }, (_, k) => `${String(k).padStart(2, "0")}:00`);

async function guncelle() {
  if (calisan) return;
  const hatalar = [];
  try {
    for (const [i, [k, ad]] of SERI.entries()) {
      calisan = `EPİAŞ'tan alınıyor: ${ad} (${i + 1} / ${SERI.length})`; u.bildir(calisan); if (u.gorunum() === "piyasa") await u.ciz();
      try { await u.istek("epias_cek", { seri: k, gun: 365 }); } catch (e) { if (k === "ptf") throw e; hatalar.push(`${ad}: ${e.message}`); }
      if (k === "yuk") await projeyeYaz();  // tahmin için gerekenler önce gelir
    }
    sonAlma = Date.now();
  } finally { calisan = null; if (u.gorunum() === "piyasa") await u.ciz(); }
  u.bildir(hatalar.length ? `PTF alındı. Alınamayanlar: ${hatalar.join("; ")}` : "Piyasa verisi güncel.", hatalar.length > 0);
}
async function projeyeYaz() {
  const v = await u.istek("epias_ptf");
  u.degistir((p) => { const { sentetik, ayar, etken, saatlik, ...kalan } = p.ptf ?? {}; p.ptf = { ayar: sentetik || !ayar ? { tavan_tl_mwh: u.acilis().ptf_tavan } : ayar, ...(etken && !sentetik ? { etken } : {}), ...v }; });
}

// Açılış ekranındaki kart: bağlanınca veriler bilgisayara iner, açılan projeye kendiliğinden yazılır
export function epiasKarti() {
  const yer = h("section", { class: "kart epias" });
  const ciz = () => {
    if (oturum.giris) return yer.replaceChildren(h("p", { class: "bilgi iyi" }, `EPİAŞ hesabınız bağlı: ${oturum.kullanici}. Gerçek fiyatlar, açtığınız projenin "Piyasa fiyatı" adımına kendiliğinden gelir.`));
    yer.replaceChildren(h("div", { class: "epias-ust" }, h("div", {}, h("h2", {}, "EPİAŞ hesabınızı bağlayın"), not("Gerçek PTF, GİP ve GÖP verisi için. Bir kere girmeniz yeter.")), ...girisAlani(ciz)));
  };
  (oturum ? Promise.resolve() : u.istek("epias_durum").then((x) => { oturum = x; })).then(ciz, () => yer.remove());
  return yer;
}
function girisAlani(bitince) {
  const ad = h("input", { id: "ep-ad", type: "email", autocomplete: "username", placeholder: "E-posta", "aria-label": "EPİAŞ e-postası" }), sifre = h("input", { id: "ep-sifre", type: "password", autocomplete: "current-password", placeholder: "Şifre", "aria-label": "EPİAŞ şifresi" }), hatirla = h("input", { type: "checkbox", checked: true });  // açılışta giren, sonraki açılışta da bağlı kalmayı bekler
  const gir = u.dene(async () => { u.bildir("EPİAŞ'a giriliyor"); try { oturum = await u.istek("epias_giris", { kullanici: ad.value, sifre: sifre.value, hatirla: !!oturum.hatirlanabilir && hatirla.checked }); } finally { sifre.value = ""; } u.bildir("EPİAŞ hesabı bağlandı."); await bitince(); });
  sifre.addEventListener("keydown", (o) => { if (o.key === "Enter") gir(); });
  return [h("div", { class: "epias-form" }, ad, sifre, h("button", { class: "ana", onclick: gir }, "Bağlan")), oturum.hatirlanabilir && h("label", { class: "kutu" }, hatirla, h("span", {}, "Bu bilgisayarda hatırla (şifreli saklanır)")), not("Şifreniz yalnız EPİAŞ'ın giriş adresine gönderilir, projeye yazılmaz.")].filter(Boolean);
}

function girisKarti() {
  return h("div", { class: "ikili" },
    kart("EPİAŞ hesabınızla bağlanın", not("PTF, GİP ve GÖP verisi doğrudan EPİAŞ Şeffaflık Platformu'ndan gelir. Hesap ücretsizdir."), ...girisAlani(guncelle)),
    kart("Hesabınız yoksa", not("Ücretsiz kayıt formu, tarayıcıya yazın:"), h("p", { class: "secilebilir" }, "kayit.epias.com.tr/epias-transparency-platform-registration-form"),
      not("Kayıt olmadan da devam edebilirsiniz: EPİAŞ sitesinden indirdiğiniz PTF dosyasını seçin."), h("div", { class: "ust" }, dosyaDugmesi("EPİAŞ dosyası seç"), h("button", { class: "sade", onclick: () => u.git("ptf") }, "Fiyatı yapıştır veya örnek kullan"))));
}

// Bugün ve yarın: açıklanan fiyat, yoksa tahmin
async function ikiGun(v) {
  const p = u.proje().ptf, gunluk = (d, g) => { const i = Math.round((Date.parse(g) - Date.parse(d.ilk_gun.slice(0, 10))) / 864e5); return i >= 0 && 24 * i + 24 <= d.fiyat_tl_mwh.length ? d.fiyat_tl_mwh.slice(24 * i, 24 * i + 24) : null; };
  let [bugun, yarin, durum, bant] = [v.bugun.fiyat, v.yarin.fiyat, v.yarin.durum, null];
  if (p && !p.sentetik) {
    if (!bugun || bugun.includes(null)) bugun = gunluk(p, v.bugun.gun);
    if (!yarin && (yarin = gunluk(p, v.yarin.gun))) durum = "kesin";
    if (!yarin && gunEkle(p.ilk_gun, p.fiyat_tl_mwh.length / 24) === v.yarin.gun) {
      const k = JSON.stringify([p.ayar, p.ilk_gun, p.fiyat_tl_mwh.length, p.fiyat_tl_mwh.at(-1), p.saatlik?.yuk?.degerler.length]);
      if (tahmin?.k !== k) tahmin = { k, r: await u.istek("ptf_tahmin", { ptf: p, gun: 1 }).catch((e) => ({ hata: e.message })) };
      if (!tahmin.r.hata) { yarin = tahmin.r.tahmin; durum = "tahmin"; bant = tahmin.r.p10 ? { ad: "onda sekiz olasılık", alt: tahmin.r.p10, ust: tahmin.r.p90 } : null; }
    }
  }
  if (!bugun && !yarin) return null;
  const etiket = { kesin: ["iyi", "Yarın açıklandı"], on: ["orta", "Yarın açıklandı, itiraz süresi bitmedi"], tahmin: ["mavi", "Yarın henüz açıklanmadı, tahmin"] }[durum] ?? ["orta", "Yarın bilinmiyor"];
  const uc = (d) => { const s = d.map((x, i) => [x, i]).sort((a, b) => a[0] - b[0]); return [s[0], s[23]]; }, bos = Array(24).fill(NaN);
  const kutu = (ad, gunu, d) => d && h("div", { class: "gun-ozet" }, h("b", {}, `${ad}, ${tarihYaz(gunu)}`), h("div", { class: "olculer" }, olcu("Ortalama", ...birimIkili(ort(d), "TL/MWh")), olcu("En pahalı saat", saatler[uc(d)[1][1]], `${birimli(uc(d)[1][0], "TL")}`), olcu("En ucuz saat", saatler[uc(d)[0][1]], `${birimli(uc(d)[0][0], "TL")}`)));
  return kart(null, h("div", { class: "ust" }, h("h2", {}, "Bugün ve yarın"), h("span", { class: `rozet ${etiket[0]}` }, etiket[1])), h("div", { class: "ikili sikisik" }, kutu("Bugün", v.bugun.gun, bugun), kutu("Yarın", v.yarin.gun, yarin)),
    zamanGrafikleri(saatler, [{ ad: "Saatlik PTF", birim: "TL/MWh", basamak: 0, boy: 210, bant, seriler: [{ ad: "Bugün", renk: RENK.soluk, veri: bugun ?? bos }, { ad: durum === "tahmin" ? "Yarın (tahmin)" : "Yarın", renk: RENK.mavi, veri: yarin ?? bos }] }]).el,
    h("details", {}, h("summary", {}, "Saat saat tablo"), h("div", { class: "tablo" }, h("table", { class: "saatlik" }, h("thead", {}, h("tr", {}, h("th", {}, "Saat"), saatler.map((x) => h("th", {}, x.slice(0, 2))))), h("tbody", {}, [["Bugün", bugun], ["Yarın", yarin]].map(([ad, d]) => d && h("tr", {}, h("td", {}, ad), d.map((x) => h("td", {}, sayi(x))))))))),
    durum === "tahmin" && tahmin.r.mae !== null && not(`Geçmişteki denemelerde ortalama hata ${birimli(tahmin.r.mae, "TL/MWh")}.`),
    h("div", { class: "ust", style: "margin-top:10px" }, h("button", { class: "ana", onclick: () => u.git("takvim") }, "Bu fiyatla simüle et"), durum === "tahmin" && h("button", { onclick: () => u.git("ptf") }, "Saat saat tahmin tablosu")));
}

function kaliteKarti(v) {
  const satir = SERI.map((x) => x[0] === "gip_tl" ? ["gip_mwh", "GİP miktarı"] : x).filter(([k]) => v.kalite[k] && sayilar(v.seriler[k]).length).map(([k, ad]) => { const q = v.kalite[k], bos = v.seriler[k].filter((x) => x == null).length; return h("tr", {}, [ad, k.endsWith("mwh") ? "MWh" : k === "yuk" ? "MW" : "TL/MWh", q.alindi ? `EPİAŞ, ${q.alindi.slice(0, 16).replace("T", " ")}${q.denendi > q.alindi ? `; son deneme ${q.denendi.slice(0, 16).replace("T", " ")}, yeni veri gelmedi` : ""}` : "Dosya veya eski kayıt", sayi(bos), sayi(q.supheli)].map((x) => h("td", {}, x))); });
  return h("details", { class: "kart", id: "piyasa-kalite" }, h("summary", {}, "Verinin kaynağı ve eksikleri"), h("div", { class: "tablo" }, h("table", {}, h("thead", {}, h("tr", {}, ["Seri", "Birim", "Kaynak ve alınma zamanı", "Boş saat", "Şüpheli değer"].map((x) => h("th", {}, x)))), h("tbody", {}, satir))),
    not(`${tarihYaz(v.gunler[0])} ile ${tarihYaz(v.gunler.at(-1))} arası, Türkiye saati (UTC+3). Şüpheli: eksi değer veya azami fiyatı aşan PTF. Boş saatler doldurulmaz.`));
}

export async function piyasaEkrani() {
  oturum ??= await u.istek("epias_durum");
  const v = await u.istek("epias_goster", { gun }), p = u.proje().ptf, S = v.seriler, dolu = (k) => sayilar(S[k]).length > 0, gunler2 = gun > 7;
  if (oturum.giris && !calisan && Date.now() - sonAlma > 36e5) { sonAlma = Date.now(); setTimeout(u.dene(guncelle), 0); }  // ekran açılınca saatte bir kendiliğinden
  if (!dolu("ptf") && p && !p.sentetik) {  // dosyadan alınan geçmiş de aynı grafikte görünür
    const ilk = Date.parse(p.ilk_gun.slice(0, 10)); S.ptf = v.gunler.flatMap((g) => { const i = Math.round((Date.parse(g) - ilk) / 864e5); return Array.from({ length: 24 }, (_, k) => (i >= 0 ? p.fiyat_tl_mwh[24 * i + k] : null) ?? null); });
  }
  const donem = h("div", { role: "group", "aria-label": "Dönem", class: "secmeli" }, DONEM.map(([g, ad]) => h("button", { "aria-pressed": String(g === gun), onclick: () => { gun = g; u.ciz(); } }, ad)));
  const ust = baslik("piyasa", "Piyasa fiyatları", donem, oturum.giris && h("button", { class: "ana", disabled: !!calisan, onclick: u.dene(guncelle) }, calisan ? "Alınıyor…" : "EPİAŞ'tan güncelle"));
  const veri = (k) => { const d = S[k].map((x) => x ?? NaN); return gunler2 ? v.gunler.map((_, i) => ortalama(d.slice(24 * i, 24 * i + 24)) ?? NaN) : d; };
  const zaman = gunler2 ? v.gunler.map((g) => `${g.slice(8)}.${g.slice(5, 7)}`) : v.gunler.flatMap((g) => saatler.map((s) => `${g.slice(8)}.${g.slice(5, 7)} ${s}`));
  const fiyatlar = [["ptf", "PTF (GÖP)", RENK.koyu], ["gip", "GİP ortalaması", RENK.mavi], ["smf", "SMF", RENK.turuncu]].filter(([k]) => dolu(k)), miktar = [["gop_mwh", "GÖP"], ["gip_mwh", "GİP"]].filter(([k]) => dolu(k));
  const fark = (() => { const d = S.gip.map((x, i) => x === null || S.ptf[i] == null ? null : x - S.ptf[i]); return ortalama(d); })();
  return [ust, not("GÖP: gün öncesi piyasası, yarının satışı. GİP: gün içi piyasası, son saatlerdeki satış. SMF: dengeleme fiyatı."), calisan && h("p", { class: "bilgi" }, calisan), !oturum.giris && girisKarti(), await ikiGun(v),
    fiyatlar.length > 0 ? kart(null, h("div", { class: "olculer", style: "margin-top:0" }, olcu("Ortalama PTF", yaz(ortalama(S.ptf)), "TL/MWh"), dolu("gip") && olcu("GİP ortalaması", yaz(ortalama(S.gip)), "TL/MWh"), fark !== null && olcu("GİP, PTF'den", `${fark < 0 ? "-" : "+"}${sayi(Math.abs(fark))}`, "TL/MWh"), dolu("smf") && olcu("SMF ortalaması", yaz(ortalama(S.smf)), "TL/MWh")),
      zamanGrafikleri(zaman, [{ ad: gunler2 ? "Günlük ortalama fiyat" : "Saatlik fiyat", birim: "TL/MWh", basamak: 0, boy: 250, seriler: fiyatlar.map(([k, ad, renk]) => ({ ad, renk, veri: veri(k) })) }, ...miktar.map(([k, ad]) => ({ ad: `${ad} eşleşen miktar`, birim: gunler2 ? "MWh, saatlik ortalama" : "MWh", basamak: 0, boy: 120, seriler: [{ ad, renk: RENK.mavi, veri: veri(k) }] }))]).el)
      : (p?.sentetik || !p) && bilgi(p ? "Şu an uydurma fiyat geçmişi kullanılıyor. Gerçek fiyat için EPİAŞ'a bağlanın veya dosya seçin." : "Henüz gerçek fiyat yok. Simülasyon, örnek bir fiyat biçimiyle çalışır."),
    dolu("ptf") && kart(null, cubuk({ baslik: "Günün saatlerine göre ortalama", birim: "TL/MWh", etiketler: Array.from({ length: 24 }, (_, i) => String(i)), seriler: fiyatlar.map(([k, ad, renk]) => ({ ad, renk, veri: Array.from({ length: 24 }, (_, s) => ortalama(S[k].filter((_, i) => i % 24 === s)) ?? 0) })) })),
    v.kalite && Object.keys(v.kalite).some(dolu) && kaliteKarti(v),
    oturum.giris && h("p", { class: "not" }, `EPİAŞ hesabı: ${oturum.kullanici}. `, h("button", { class: "sade", onclick: u.dene(async () => { oturum = await u.istek("epias_cikis"); u.ciz(); }) }, "Çıkış yap"))];
}
