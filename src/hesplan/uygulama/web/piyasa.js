// Piyasa ekranı: gelecek 7 günün PTF'si ve planı; altında gerçekleşen GÖP, GİP ve dengeleme fiyatları. Kurallar: docs/kararlar/0017-epias-ve-arayuz.md, 0058-haftalik-piyasa.md
import { cubuk, h, RENK, sayi, zamanGrafikleri } from "./grafik.js";
import { acilir, baslik, bilgi, kart, not, olcu, ort } from "./ekranlar.js";
import { dosyaDugmesi, gunEkle, tarihYaz } from "./ptf.js";
import { birimli } from "./olcu.js";
import { gopDurumu, gunBul, gunKarti, saatKarti } from "./ptfgun.js";
import { gerceklesen, haftaKartlari } from "./ptfhafta.js";

let u, gun = 7, calisan = null, oturum = null, sonAlma = 0, tahmin = null;
export const bagla = (uygulama) => { u = uygulama; };
const DONEM = [[3, "3 gün"], [7, "1 hafta"], [30, "1 ay"], [365, "1 yıl"]];
const SERI = [["ptf", "PTF"], ["yuk", "yük tahmini"], ["ruzgar", "rüzgâr tahmini"], ["gip", "GİP fiyatı"], ["smf", "SMF"], ["gop_mwh", "GÖP miktarı"], ["gip_tl", "GİP hacmi"]];
const sayilar = (d) => d.filter((x) => x !== null && Number.isFinite(x)), ortalama = (d) => { const x = sayilar(d); return x.length ? ort(x) : null; };
const yaz = (x, b = 0) => x === null ? "yok" : sayi(x, b), saatler = Array.from({ length: 24 }, (_, k) => `${String(k).padStart(2, "0")}:00`);

async function guncelle() {
  if (calisan) return;
  const hatalar = [];
  try {
    for (const [i, [k, ad]] of SERI.entries()) {
      calisan = `EPİAŞ'tan alınıyor: ${ad} (${i + 1} / ${SERI.length})`; u.bildir(calisan); if (u.gorunum() === "piyasa") await u.ciz();
      try { await u.istek("epias_cek", { seri: k, gun: 365 }); } catch (e) { if (k === "ptf") throw e; hatalar.push(`${ad}: ${e.message}`); }
      if (k === "ruzgar") {  // tahmin için gerekenler önce gelir
        u.bildir("Türkiye geneli güneş tahmini alınıyor");
        try { await u.istek("ulke_hava"); } catch (e) { hatalar.push(`güneş tahmini: ${e.message}`); }
        await projeyeYaz();
      }
    }
    sonAlma = Date.now();
  } finally { calisan = null; if (u.gorunum() === "piyasa") await u.ciz(); }
  u.bildir(hatalar.length ? `PTF alındı. Alınamayanlar: ${hatalar.join("; ")}` : "Piyasa verisi güncel.", hatalar.length > 0);
}
async function projeyeYaz() {
  const v = await u.istek("epias_ptf");
  u.degistir((p) => { const { sentetik, ayar, etken } = p.ptf ?? {}; p.ptf = { ayar: sentetik || !ayar ? { tavan_tl_mwh: u.acilis().ptf_tavan } : ayar, ...(etken && !sentetik ? { etken } : {}), ...v }; });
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

// Yarının fiyatı projede ve EPİAŞ kaydında ayrı ayrı durabilir. Kesin fiyat ön fiyata, o da tahmine üstündür;
// eşitlikte tablo ve planların kullandığı proje fiyatı gösterilir. eski: projedeki fiyat EPİAŞ'takinden geride
const SIRA = { kesin: 2, on: 1 };
function yarinFiyati(v, p) {
  const proje = p && !p.sentetik ? gunBul(p, v.yarin.gun) : null, durum = proje ? (p.on_gun === v.yarin.gun ? "on" : "kesin") : null, a = SIRA[durum] ?? 0, b = SIRA[v.yarin.durum] ?? 0;
  return a > 0 && a >= b ? { veri: proje, durum, bant: null, eski: false } : { veri: v.yarin.fiyat, durum: v.yarin.durum, bant: null, eski: !!p && !p.sentetik && b > a };
}
// EPİAŞ kaydındaki yarın fiyatı projedekinden yeniyse iki PTF ekranı da bunu söyler
export const eskiFiyat = (v, p) => yarinFiyati(v, p).eski && h("div", { class: "bilgi", id: "ptf-eski" }, `EPİAŞ kaydında yarının ${v.yarin.durum === "kesin" ? "kesin" : "ilk"} fiyatı var, projede yok. Aşağıdaki tablo ve planlar projedeki fiyatı kullanır. `, h("button", { onclick: u.dene(async () => { await projeyeYaz(); await u.ciz(); }) }, "EPİAŞ fiyatını projeye al"));
// Dün, bugün ve yarın: açıklanan fiyat, yarın için yoksa tahmin
async function gunler(v) {
  const p = u.proje().ptf?.sentetik ? null : u.proje().ptf ?? null, yarin = yarinFiyati(v, p);
  if (p && !yarin.veri) {
    const n = p.fiyat_tl_mwh.length;
    if (gunEkle(p.ilk_gun, n / 24) === v.yarin.gun) {
      const k = JSON.stringify([p.ayar, p.ilk_gun, n, p.fiyat_tl_mwh.at(-1), Object.entries(p.saatlik ?? {}).map(([a, d]) => [a, d.degerler.length, d.degerler.at(-1)])]);
      if (tahmin?.k !== k) tahmin = { k, r: await u.istek("ptf_tahmin", { ptf: p, gun: 1 }).catch((e) => ({ hata: e.message })) };
      const r = tahmin.r;
      if (!r.hata) Object.assign(yarin, { veri: r.tahmin, durum: "tahmin", bant: r.p10 ? { ad: "yarın, onda sekiz olasılık", alt: r.p10, ust: r.p90 } : null });
    }
  }
  const t = yarin.durum === "tahmin";
  return gunKarti(v, p, yarin, [t && tahmin.r.mae !== null && not(`Yarının tahmini, geçmişteki denemelerde ortalama ${birimli(tahmin.r.mae, "TL/MWh")} yanıldı${tahmin.r.basit_mae ? `; önceki günü kopyalamak ${birimli(tahmin.r.basit_mae, "TL/MWh")} yanılırdı` : ""}.`),
    h("div", { class: "ust", style: "margin-top:10px" }, h("button", { class: "ana", onclick: () => u.git("takvim") }, "Bu fiyatla simüle et"), h("button", { onclick: () => u.git("ptf") }, "PTF tahmini ekranı"))]);
}

function kaliteKarti(v) {
  const satir = SERI.map((x) => x[0] === "gip_tl" ? ["gip_mwh", "GİP miktarı"] : x).filter(([k]) => v.kalite[k] && sayilar(v.seriler[k]).length).map(([k, ad]) => { const q = v.kalite[k], bos = v.seriler[k].filter((x) => x == null).length; return h("tr", {}, [ad, k.endsWith("mwh") ? "MWh" : ["yuk", "ruzgar"].includes(k) ? "MW" : "TL/MWh", q.alindi ? `EPİAŞ, ${q.alindi.slice(0, 16).replace("T", " ")}${q.denendi > q.alindi ? `; son deneme ${q.denendi.slice(0, 16).replace("T", " ")}, yeni veri gelmedi` : ""}` : "Dosya veya eski kayıt", sayi(bos), sayi(q.supheli)].map((x) => h("td", {}, x))); });
  return h("details", { class: "kart", id: "piyasa-kalite" }, h("summary", {}, "Verinin kaynağı ve eksikleri"), h("div", { class: "tablo" }, h("table", {}, h("thead", {}, h("tr", {}, ["Seri", "Birim", "Kaynak ve alınma zamanı", "Boş saat", "Şüpheli değer"].map((x) => h("th", {}, x)))), h("tbody", {}, satir))),
    not(`${tarihYaz(v.gunler[0])} ile ${tarihYaz(v.gunler.at(-1))} arası, Türkiye saati (UTC+3). Şüpheli: eksi değer veya azami fiyatı aşan PTF. Boş saatler doldurulmaz.`));
}

export async function piyasaEkrani() {
  oturum ??= await u.istek("epias_durum");
  const v = await u.istek("epias_goster", { gun }), p = u.proje().ptf, S = v.seriler, dolu = (k) => sayilar(S[k]).length > 0, gunler2 = gun > 7;
  if (oturum.giris && !calisan && Date.now() - sonAlma > 36e5) { sonAlma = Date.now(); setTimeout(u.dene(guncelle), 0); }  // ekran açılınca saatte bir kendiliğinden
  const ay = await u.istek("epias_goster", { gun: 31 });
  for (const x of [v, ay]) if (!sayilar(x.seriler.ptf).length && p && !p.sentetik) {  // dosyadan alınan geçmiş de görünür
    const ilk = Date.parse(p.ilk_gun.slice(0, 10)); x.seriler.ptf = x.gunler.flatMap((g) => { const i = Math.round((Date.parse(g) - ilk) / 864e5); return Array.from({ length: 24 }, (_, k) => (i >= 0 ? p.fiyat_tl_mwh[24 * i + k] : null) ?? null); });
  }
  const donem = h("div", { role: "group", "aria-label": "Dönem", class: "secmeli" }, DONEM.map(([g, ad]) => h("button", { "aria-pressed": String(g === gun), onclick: () => { gun = g; u.ciz(); } }, ad)));
  const ust = baslik("piyasa", "Piyasa fiyatları", oturum.giris && h("button", { class: "ana", disabled: !!calisan, onclick: u.dene(guncelle) }, calisan ? "Alınıyor…" : "EPİAŞ'tan güncelle"));
  const veri = (k) => { const d = S[k].map((x) => x ?? NaN); return gunler2 ? v.gunler.map((_, i) => ortalama(d.slice(24 * i, 24 * i + 24)) ?? NaN) : d; };
  const zaman = gunler2 ? v.gunler.map((g) => `${g.slice(8)}.${g.slice(5, 7)}`) : v.gunler.flatMap((g) => saatler.map((s) => `${g.slice(8)}.${g.slice(5, 7)} ${s}`));
  const fiyatlar = [["ptf", "PTF (GÖP)", RENK.koyu], ["gip", "GİP ortalaması", RENK.mavi], ["smf", "SMF", RENK.turuncu]].filter(([k]) => dolu(k)), miktar = [["gop_mwh", "GÖP"], ["gip_mwh", "GİP"]].filter(([k]) => dolu(k));
  const donemVar = Object.values(ay.seriler).some((d) => sayilar(d).length > 0) || fiyatlar.length > 0;
  const fark = (() => { const d = S.gip.map((x, i) => x === null || S.ptf[i] == null ? null : x - S.ptf[i]); return ortalama(d); })();
  const gercek = p && !p.sentetik;
  return [ust, h("p", { id: "gop-durumu" }, h("b", {}, gopDurumu()), " Teklif 12:30'da kapanır."), calisan && h("p", { class: "bilgi" }, calisan), !oturum.giris && !gercek && girisKarti(),
    eskiFiyat(v, p), ...await haftaKartlari(v.yarin.gun),
    h("h2", { class: "bolum" }, "Geçmiş fiyatlar"), gerceklesen(ay), not("PTF: gün öncesi piyasasının (GÖP) fiyatı. GİP: gün içi piyasası, son saatlerdeki satış. SMF: dengeleme fiyatı."), await gunler(v), saatKarti(),
    donemVar ? acilir("piyasa-donem", "PTF, GİP ve dengeleme fiyatı: grafik", false, donem, fiyatlar.length > 0 && h("div", { class: "olculer" }, olcu("Ortalama PTF", yaz(ortalama(S.ptf)), "TL/MWh"), dolu("gip") && olcu("GİP ortalaması", yaz(ortalama(S.gip)), "TL/MWh"), fark !== null && olcu("GİP, PTF'den", `${fark < 0 ? "-" : "+"}${sayi(Math.abs(fark))}`, "TL/MWh"), dolu("smf") && olcu("SMF ortalaması", yaz(ortalama(S.smf)), "TL/MWh")),
      fiyatlar.length > 0 && zamanGrafikleri(zaman, [{ ad: gunler2 ? "Günlük ortalama fiyat" : "Saatlik fiyat", birim: "TL/MWh", basamak: 0, boy: 250, seriler: fiyatlar.map(([k, ad, renk]) => ({ ad, renk, veri: veri(k) })) }, ...miktar.map(([k, ad]) => ({ ad: `${ad} eşleşen miktar`, birim: gunler2 ? "MWh, saatlik ortalama" : "MWh", basamak: 0, boy: 120, seriler: [{ ad, renk: RENK.mavi, veri: veri(k) }] }))]).el)
      : (p?.sentetik || !p) && bilgi(p ? "Şu an uydurma fiyat geçmişi kullanılıyor. Gerçek fiyat için EPİAŞ'a bağlanın veya dosya seçin." : "Henüz gerçek fiyat yok. Simülasyon, örnek bir fiyat biçimiyle çalışır."),
    dolu("ptf") && acilir("piyasa-saat-ort", "Günün hangi saati pahalı?", false, cubuk({ baslik: "Günün saatlerine göre ortalama", birim: "TL/MWh", etiketler: Array.from({ length: 24 }, (_, i) => String(i)), seriler: fiyatlar.map(([k, ad, renk]) => ({ ad, renk, veri: Array.from({ length: 24 }, (_, s) => ortalama(S[k].filter((_, i) => i % 24 === s)) ?? 0) })) })),
    v.kalite && Object.keys(v.kalite).some(dolu) && kaliteKarti(v), !oturum.giris && gercek && girisKarti(),
    oturum.giris && h("p", { class: "not" }, `EPİAŞ hesabı: ${oturum.kullanici}. `, h("button", { class: "sade", onclick: u.dene(async () => { oturum = await u.istek("epias_cikis"); u.ciz(); }) }, "Çıkış yap"))];
}
