// Hesap ayarları: hesabı ince ayarlayan bütün değerler tek ekranda, konularına göre.
import { ptfAyarlari } from "./ptf.js";
import { h } from "./grafik.js";
import { baslik, fiz, kart, not, secim, tesis } from "./ekranlar.js";
import { kaynagi } from "./uniteler.js";

let u;
export const bagla = (uygulama) => { u = uygulama; };

export function ayarlarEkrani() {
  const p = u.proje(), s = p.santraller[u.secili()], st = s.santral, m = st.makine, t = tesis(), b = (t.boru ??= {}), f = fiz(), e = f.ekonomi, ciz = () => setTimeout(u.ciz, 0);
  const alan = (o, k, ad, birim, varsayilan, ek = {}) => u.sayiAlani({ alt: 0, bos: true, ...ek, ad, birim, deger: o[k] ?? varsayilan, yaz: (x) => { if (x === null) delete o[k]; else o[k] = x; ciz(); } });
  const kutu = (ad, aciklama, deger, yaz) => { const c = h("input", { type: "checkbox", checked: deger, onchange: () => { u.degistir(() => yaz(c.checked)); u.ciz(); } }); return h("label", { class: "kutu" }, c, h("span", {}, ad, h("small", { class: "not", style: "display:block" }, aciklama))); };
  const don = (...is) => h("button", { class: "sade", onclick: () => { u.degistir(() => is.forEach((x) => x())); u.ciz(); u.bildir("Bu bölüm başlangıç değerlerine döndü."); } }, "Başlangıç değerlerine dön");
  const sil = (o, ...k) => () => { for (const x of k) delete o[x]; };
  const yuzde = { carpan: 0.01, ust: 100 };
  return [baslik("ayarlar", "Hesap ayarları"), not("Hesabı değiştiren ince ayarlar burada toplanır. Boş bırakılan kutu başlangıç değerini kullanır. Aynı değerler kendi ekranlarında da görünür."),
    h("div", { class: "izgara ayarlar" },
      kart("Göl seviyesi ve düşü", kutu("Düşü göl seviyesine göre değişsin", "Göl dolunca aynı sudan daha çok enerji çıkar. Türbinden çok su geçince çıkıştaki dere yükselir, düşü azalır. Kapatılırsa düşü hep modeldeki değerde kalır ve hesap hızlanır.", !p.ayar?.sabit_dusu, (x) => { p.ayar = { ...p.ayar, sabit_dusu: !x }; }),
        alan(s.rezervuar, "son_min_hm3", "Plan bitince gölde kalacak en az su", "hm³", s.rezervuar.baslangic_hm3), don(() => { delete p.ayar?.sabit_dusu; }, sil(s.rezervuar, "son_min_hm3"))),
      m?.uniteler ? kart("Ünite açma kapama", kaynagi(st)) : m ? kart("Ünite açma kapama", alan(m, "en_az_calisma_saat", "Açılınca en az çalışma", "saat", 3), alan(m, "en_az_durus_saat", "Durunca en az bekleme", "saat", 1), alan(m, "start_gideri_tl", "Bir açılışın gideri", "TL", 0),
        alan(m, "en_az_debi_orani", "En az yük", "%", null, { ...yuzde, ipucu: "Boş bırakılırsa türbin tipinin değeri kullanılır." }), alan(m, "bastaki_unite", "Dönem başında çalışan", "ünite", null, { ust: m.unite_sayisi ?? 1, tam: true }), don(sil(m, "en_az_calisma_saat", "en_az_durus_saat", "start_gideri_tl", "en_az_debi_orani", "bastaki_unite")))
        : kart("Ünite açma kapama", not("Türbin tipi seçilince açılır."), h("button", { onclick: () => u.git("turbin") }, "Türbin seç")),
      m?.boru_capi_m ? kart("Boru akışı ve su darbesi", alan(m, "boru_puruzlulugu_mm", "Pürüzlülük", "mm", 0.1, { alt: 0.001, ust: 50 }), alan(m, "yerel_kayip_k", "Yerel kayıp katsayısı K", "", 0, { ust: 100 }), alan(m, "su_sicakligi_c", "Su sıcaklığı", "°C", 15, { ust: 40 }), alan(b, "kapanma_s", "Vananın kapanma süresi", "s", 6, { ust: 600 }), alan(b, "kalinlik_mm", "Boru et kalınlığı", "mm", null, { alt: 1, ust: 500, ipucu: "Boş bırakılırsa basınca göre hesaplanır." }),
        don(sil(m, "boru_puruzlulugu_mm", "yerel_kayip_k", "su_sicakligi_c"), sil(b, "kapanma_s", "kalinlik_mm", "agiz_derinligi_m")))
        : kart("Boru akışı ve su darbesi", not("Boru çapı ve boyu yazılınca açılır."), h("button", { onclick: () => u.git("suyolu") }, "Boruyu yaz")),
      kart("Fiyat tahmini", ...(p.ptf ? ptfAyarlari(p.ptf) : [not("Geçmiş fiyat yüklenince açılır."), h("button", { onclick: () => u.git("ptf") }, "Geçmiş fiyat yükle")])),
      kart("Su kuralları", alan(st, "savak_maks_m3s", "Savak kapasitesi", "m³/s", null, { ipucu: "Boş bırakılırsa sınırsız sayılır." }), secim("Can suyu", st.can_suyu_yolu ?? "baypas", [["baypas", "Türbinden geçmez"], ["turbin", "Türbinden geçebilir"]], (v) => { st.can_suyu_yolu = v; }), alan(st, "iletim_kaybi_orani", "İletim kaybı", "%", 0, { ...yuzde, ust: 99 }), not("Can suyunun miktarı Su ve hidroloji ekranında yazılır.")),
      kart("Yatırım hesabı", alan(e, "iskonto_orani", "Reel iskonto oranı", "%", 0.08, yuzde), alan(e, "omur_yil", "İşletme süresi", "yıl", 40, { alt: 1, ust: 200, tam: true }), alan(e, "insaat_yil", "İnşaat süresi", "yıl", 3, { alt: 1, ust: 3, tam: true }), alan(e, "vergi_orani", "Kurumlar vergisi", "%", 0.25, { ...yuzde, ust: 99 }),
        alan(f, "gerceklesme_orani", "Gelir gerçekleşme oranı", "%", 0.85, { ...yuzde, alt: 1, ipucu: "Plan fiyatı önceden bilir. Gerçekte gelirin ne kadarına ulaşılacağının varsayımıdır." }), alan(f, "kur_tl_usd", "Dolar kuru", "TL/USD", 51.4, { alt: 0.01 }), don(() => { Object.assign(e, { iskonto_orani: 0.08, omur_yil: 40, insaat_yil: 3, vergi_orani: 0.25 }); f.gerceklesme_orani = 0.85; f.kur_tl_usd = 51.4; })))];
}
