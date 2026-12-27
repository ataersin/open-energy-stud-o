"""Formül kayıtları ve hesap izi: bir planın bir adımında hangi formül hangi sayılarla çalıştı.

İkinci bir hesap motoru değildir. Ara değerler motorun kendi fonksiyonlarından gelir, sonuç plandan okunur;
sayılar formülde yerine konunca çıkan değer de yanına yazılır, ikisi tutmuyorsa söylenir.
Kurallar: docs/kararlar/0032-formul-kayitlari.md
"""

import math
from dataclasses import asdict, dataclass
from itertools import pairwise

from hesplan.fizik import SU_YOGUNLUGU, YERCEKIMI, guc_mw
from hesplan.kaskat import Kaskat
from hesplan.makine import (
    dusu_ve_verim,
    guc_siniri_mw,
    kuyruksuyundan_bagimsiz,
    santral_gucu_mw,
)
from hesplan.su_yolu import LAMINER, TURBULANSLI, kayiplar, surtunme_katsayisi
from hesplan.uniteler import net_dusu, unite_satirlari

# Değerin nereden geldiği; "fiyat" ve "su" serilerinin kaynağını (ölçüm, tahmin...) ekran yazar
SABIT, GIRDI, HESAP, FIYAT, SU = "sabit", "girdi", "hesap", "fiyat", "su"
TOLERANS = 2e-6  # kayıttaki seriler yedi anlamlı basamaklıdır


@dataclass(frozen=True)
class Formul:
    kimlik: str
    ad: str
    denklem: str
    sonuc: tuple[str, str, str]  # simge, ad, birim
    degiskenler: tuple[tuple[str, str, str, str], ...]  # simge, ad, birim, tür
    islevler: tuple[str, ...]  # hesplan içindeki yer
    kaynak: str
    belge: str  # docs/kararlar içindeki dosya; tarihini ve ayrıntıyı o taşır
    gecerlilik: str
    testler: tuple[str, ...]  # beklenen değeri motordan bağımsız bulunmuş testler


def _kiyas(*konular):
    return tuple(f"tests/test_kiyas.py::test_kiyas[{k}]" for k in konular)


KAYITLAR = (
    Formul(
        "HES-GUC-01",
        "Suyun verdiği güç",
        "P_h = ρ · g · Q · H · η / 10⁶",
        ("P_h", "Jeneratör sınırından önceki güç", "MW"),
        (
            ("ρ", "Suyun yoğunluğu", "kg/m³", SABIT),
            ("g", "Yerçekimi ivmesi", "m/s²", SABIT),
            ("Q", "Türbin debisi", "m³/s", HESAP),
            ("H", "Net düşü", "m", HESAP),
            ("η", "Toplam verim", "", HESAP),
        ),
        ("fizik.guc_mw",),
        "Hidrolik güç tanımı (akışkanlar mekaniği temel bağıntısı)",
        "0001-hesap-kurallari.md",
        "Debi adım boyunca sabittir.",
        ("tests/test_fizik.py::test_elle_hesaplanan_guc", *_kiyas("Tek santral, güç")),
    ),
    Formul(
        "HES-GUC-02",
        "Santralin gücü",
        "P = min(P_h, P_s)",
        ("P", "Güç", "MW"),
        (
            ("P_h", "Suyun verdiği güç", "MW", HESAP),
            ("P_s", "Çalışan ünitelerin jeneratör sınırı", "MW", HESAP),
        ),
        ("makine.santral_gucu_mw", "makine.guc_siniri_mw"),
        "Ünitenin jeneratörü, tek başına anma düşüsünde ulaştığı en büyük güce göre seçilmiş sayılır",
        "0010-degisken-dusu.md",
        "Sınır yalnız göl seviyesi düşüyü modeldeki net düşünün üstüne çıkarınca devreye girebilir.",
        ("tests/test_formuller.py::test_degisken_dusu_ve_jenerator_siniri",),
    ),
    Formul(
        "HES-DUSU-01",
        "Net düşü",
        "H = H₀ − h − Δ",
        ("H", "Net düşü", "m"),
        (
            ("H₀", "Boru kaybından önceki düşü", "m", GIRDI),
            ("h", "Boru kaybı", "m", HESAP),
            ("Δ", "Kuyruksuyunun yükselmesi", "m", HESAP),
        ),
        ("makine.dusu_ve_verim",),
        "Enerji denkleminde düşü kaybı",
        "0005-makine.md",
        "Türbin girişindeki hız yükü sayılmaz. Dere yazılmadıysa ve Pelton türbinde Δ sıfırdır.",
        (
            "tests/test_makine.py::test_guc_boru_kaybini_dusurur",
            *_kiyas("Ünite verimi, 2 üniteden 1'i %60 yükte"),
        ),
    ),
    Formul(
        "HES-DUSU-02",
        "Göl seviyesinden gelen düşü",
        "H₀ = a + (b − a) · (V − Vₐ) / (V_b − Vₐ)",
        ("H₀", "Boru kaybından önceki düşü", "m"),
        (
            ("V", "Adım başı ve sonu hacminin ortalaması", "hm³", HESAP),
            ("Vₐ", "Eğride alttaki (dışarıda uçtaki) nokta, hacim", "hm³", GIRDI),
            ("a", "O noktada düşü", "m", GIRDI),
            ("V_b", "Eğride üstteki nokta, hacim", "hm³", GIRDI),
            ("b", "Üstteki noktada düşü", "m", GIRDI),
        ),
        ("senaryo.Rezervuar.dusu", "simulator.simule_et"),
        "Kot-hacim eğrisinde doğrusal ara değer",
        "0010-degisken-dusu.md",
        "Eğrinin dışında uç değer kullanılır. Kuyruksuyu bu adımda ortalama akıştaki yerindedir.",
        (
            "tests/test_degisken_dusu.py::test_guc_adim_ortasindaki_seviyeden",
            *_kiyas("Değişken düşü, 24 saat 10 m³/s"),
        ),
    ),
    Formul(
        "HES-KUYRUK-01",
        "Kuyruksuyunun yükselmesi (Manning)",
        "Δ = y(Q) − y(Q₀),  Q = B·y · (B·y / (B + 2y))^(2/3) · √S / n",
        ("Δ", "Kuyruksuyunun yükselmesi", "m"),
        (
            ("Q", "Türbinden geçen su", "m³/s", HESAP),
            ("Q₀", "Ortalama akış", "m³/s", GIRDI),
            ("B", "Dere genişliği", "m", GIRDI),
            ("S", "Dere eğimi", "", GIRDI),
            ("n", "Manning pürüzlülüğü", "", GIRDI),
        ),
        ("kuyruksuyu.Dere.yukselme", "makine.Makine.kuyruk_yukselmesi"),
        "Dikdörtgen kesitte düzgün akım, Manning denklemi",
        "0038-kuyruksuyu-ve-rampa.md",
        "Dere uzun ve düzgündür; aşağıdaki barajın kabartması, savaklanan su ve yayılma süresi sayılmaz. "
        "Ortalamanın altındaki akışta Δ sıfırdır.",
        ("tests/test_kuyruksuyu.py::test_derinlik_manning_denklemini_saglar",),
    ),
    Formul(
        "HES-KAYIP-01",
        "Boruda sürtünme kaybı (Darcy-Weisbach)",
        "h_s = f · (L / D) · v² / 2g",
        ("h_s", "Sürtünme kaybı", "m"),
        (
            ("f", "Sürtünme katsayısı", "", HESAP),
            ("L", "Boru boyu", "m", GIRDI),
            ("D", "Boru çapı", "m", GIRDI),
            ("v", "Borudaki hız", "m/s", HESAP),
            ("g", "Yerçekimi ivmesi", "m/s²", SABIT),
        ),
        ("su_yolu.kayiplar",),
        "Darcy-Weisbach denklemi",
        "0012-su-yolu.md",
        "Boru tek çaplı, dolu ve akış kararlıdır. Üniteler ortak boruyu kullanır.",
        _kiyas("Cebri boru kaybı (Darcy-Weisbach ve yerel)"),
    ),
    Formul(
        "HES-KAYIP-02",
        "Sürtünme katsayısı (Colebrook-White)",
        "1 / √f = −2 · log₁₀(ε / (1000 · 3,7 · D) + 2,51 / (Re · √f))",
        ("f", "Sürtünme katsayısı", ""),
        (
            ("ε", "Pürüzlülük", "mm", GIRDI),
            ("D", "Boru çapı", "m", GIRDI),
            ("Re", "Reynolds sayısı", "", HESAP),
        ),
        ("su_yolu.surtunme_katsayisi",),
        "Colebrook-White denklemi; ilk değer Swamee-Jain",
        "0012-su-yolu.md",
        "Denklem Re 4000 ve üstünde geçerlidir; 1000, pürüzlülüğü mm'den m'ye çevirir. Re 2300 ve altında "
        "f = 64 / Re, arada doğrusal geçiş kullanılır ve o adımda kullanılan denklem yazılır.",
        (
            "tests/test_su_yolu.py::test_colebrook_ayri_cozucuyle",
            "tests/test_su_yolu.py::test_laminer_ve_gecis",
        ),
    ),
    Formul(
        "HES-KAYIP-03",
        "Yerel kayıp",
        "h_y = K · v² / 2g",
        ("h_y", "Yerel kayıp", "m"),
        (
            ("K", "Ağız, dirsek ve vana toplamı", "", GIRDI),
            ("v", "Borudaki hız", "m/s", HESAP),
            ("g", "Yerçekimi ivmesi", "m/s²", SABIT),
        ),
        ("su_yolu.kayiplar",),
        "Yerel kayıp denklemi; önerilen K değerleri yaygın ders kitabı değerleridir",
        "0012-su-yolu.md",
        "K, ölçülmüş veya üreticiden alınmış değilse varsayımdır.",
        ("tests/test_su_yolu.py::test_yerel_kayip",),
    ),
    Formul(
        "HES-KAYIP-04",
        "Elle yazılan boru kaybı",
        "h = h_tam · (Q / Q_tam)²",
        ("h", "Boru kaybı", "m"),
        (
            ("h_tam", "Tam debide kayıp", "m", GIRDI),
            ("Q", "Türbin debisi", "m³/s", HESAP),
            ("Q_tam", "En büyük türbin debisi", "m³/s", GIRDI),
        ),
        ("makine.Makine.boru_kaybi",),
        "Sürtünme katsayısı sabit kabul edilince kayıp debinin karesiyle değişir",
        "0005-makine.md",
        "Boru çapı ve boyu yazılmadıysa kullanılır; katsayının debiyle değişimi sayılmaz.",
        _kiyas("Ünite verimi, 2 üniteden 1'i %60 yükte"),
    ),
    Formul(
        "HES-VERIM-01",
        "Toplam verim",
        "η = min(1, η_maks · (1 − k) · r · w)",
        ("η", "Toplam verim", ""),
        (
            ("η_maks", "Türbin, jeneratör ve trafo: en yüksek verim", "", GIRDI),
            ("k", "İletim kaybı oranı", "", GIRDI),
            ("r", "Bu yükte verimin en yüksek verime oranı", "", HESAP),
            ("w", "Suyun ağırlığının 1000 × 9,81 N/m³'e oranı", "", GIRDI),
        ),
        ("makine.dusu_ve_verim", "makine.Makine.goreli_verim"),
        "Göreli verim eğrileri RETScreen küçük HES modelinden, INL HydroGenerate belgesiyle karşılaştırıldı",
        "0005-makine.md",
        "Eğriler tipik türbini anlatır; üretici eğrisi varsa o girilmelidir. Üniteler eştir ve debiyi eşit "
        "paylaşır. Türbin seçilmediyse r ve w 1'dir.",
        (
            "tests/test_makine.py::test_goreli_verim",
            *_kiyas("Ünite verimi, 2 üniteden 1'i %60 yükte", "Hesaplanan en büyük net güç"),
        ),
    ),
    Formul(
        "HES-UNITE-01",
        "Farklı ünitelerin toplam gücü",
        "P = Σ min(P_h, P_s),  her ünitede P_h = ρ · g · Q_j · H · η_j / 10⁶",
        ("P", "Güç", "MW"),
        (
            ("Q", "Ünite debilerinin toplamı", "m³/s", HESAP),
            ("H", "Net düşü (ortak boru)", "m", HESAP),
            ("n", "Çalışan ünite", "adet", HESAP),
        ),
        ("uniteler.unite_satirlari", "uniteler.paylastir"),
        "Hidrolik güç tanımı; aynı toplam debide en çok gücü veren paylaşım aranır",
        "0033-farkli-uniteler.md",
        "Boru bütün ünitelerde ortaktır. Performans tablosu yoksa verim eğrisi tipik türbini anlatır. "
        "Kavitasyon ve titreşim hesaplanmaz; bilinen aralıklar yasak bölge olarak yazılır.",
        (
            "tests/test_uniteler.py::test_iki_farkli_unitede_debi_paylasimi",
            "tests/test_uniteler.py::test_uc_unitede_paylasim_sayimla_ayni",
        ),
    ),
    Formul(
        "HES-SU-01",
        "Göl su dengesi",
        "V₂ = V₁ + 0,0036 · Δt · (Q_g + Q_ü − Q − Q_s − Q_c)",
        ("V₂", "Adım sonunda göl", "hm³"),
        (
            ("V₁", "Adım başında göl", "hm³", HESAP),
            ("Δt", "Adım süresi", "saat", GIRDI),
            ("Q_g", "Gelen su", "m³/s", SU),
            ("Q_ü", "Üst santralden gelen", "m³/s", HESAP),
            ("Q", "Türbin debisi", "m³/s", HESAP),
            ("Q_s", "Savak", "m³/s", HESAP),
            ("Q_c", "Türbinden geçmeyen can suyu", "m³/s", GIRDI),
        ),
        ("simulator.simule_et",),
        "Kütlenin korunumu; 0,0036 = 3600 s / 10⁶",
        "0001-hesap-kurallari.md",
        "Buharlaşma, sızma ve göle düşen yağış sayılmaz.",
        (
            "tests/test_simulator.py::test_sabit_debi_elle_hesap",
            *_kiyas("Tek santral, türbin suyu", "Darbeli akış: altta biriken su"),
        ),
    ),
    Formul(
        "HES-KASKAT-01",
        "Üst santralden gelen su",
        "Q_ü(t) = Q_üst(t − τ)",
        ("Q_ü", "Üst santralden gelen", "m³/s"),
        (
            ("τ", "Suyun ulaşım süresi", "saat", GIRDI),
            ("Q_üst", "Üst santralin o saatte bıraktığı su", "m³/s", HESAP),
        ),
        ("kaskat.yurut", "kaskat.birakilan"),
        "Saf gecikme (öteleme)",
        "0003-kaskat.md",
        "Süre debiye göre değişmez, dalga yayılmaz, yolda kayıp yoktur.",
        _kiyas(
            "Darbeli akış, 3 saat gecikme: 8. saatte gelen",
            "Darbeli akış: 7. ve 9. saatte gelen toplam",
        ),
    ),
    Formul(
        "HES-GELIR-01",
        "Adımın geliri",
        "G = P · Δt · PTF − n · C",
        ("G", "Gelir", "TL"),
        (
            ("P", "Güç", "MW", HESAP),
            ("Δt", "Adım süresi", "saat", GIRDI),
            ("PTF", "Fiyat", "TL/MWh", FIYAT),
            ("n", "Bu adımda açılan ünite", "adet", HESAP),
            ("C", "Bir açılışın gideri", "TL", GIRDI),
        ),
        ("simulator.simule_et",),
        "Gün öncesi piyasasında satış geliri tanımı",
        "0001-hesap-kurallari.md",
        "Fiyat önceden bilinir sayılır. Dengesizlik bedeli, vergi ve kesintiler yoktur.",
        (
            *_kiyas("Tek santral, gelir"),
            "tests/test_makine.py::test_simulator_unite_ihlallerini_bulur",
        ),
    ),
    Formul(
        "HES-GELIR-02",
        "Adımın geliri, farklı üniteler",
        "G = P · Δt · PTF − C_a − C_d",
        ("G", "Gelir", "TL"),
        (
            ("P", "Güç", "MW", HESAP),
            ("Δt", "Adım süresi", "saat", GIRDI),
            ("PTF", "Fiyat", "TL/MWh", FIYAT),
            ("C_a", "Bu adımda açılan ünitelerin gider toplamı", "TL", HESAP),
            ("C_d", "Bu adımda duran ünitelerin gider toplamı", "TL", HESAP),
        ),
        ("simulator.simule_et",),
        "Gün öncesi piyasasında satış geliri tanımı",
        "0033-farkli-uniteler.md",
        "Fiyat önceden bilinir sayılır. Dengesizlik bedeli, vergi ve kesintiler yoktur.",
        ("tests/test_uniteler.py::test_acma_kapama_giderleri_gelirden_duser",),
    ),
    Formul(
        "HES-PLAN-01",
        "Planın amacı",
        "en büyük Σ G",
        ("Σ G", "Bütün santrallerin toplam geliri", "TL"),
        (),
        ("planlayici.planla_kaskat", "dogrusal_model", "unite", "degisken_dusu.planla_degisken"),
        "Doğrusal ve karışık tamsayılı programlama; çözücü HiGHS (SciPy)",
        "0001-hesap-kurallari.md",
        "Ünite kararları veya değişken düşü varsa sonuç yaklaşıktır; ne kadar yakın olduğu Denetim sekmesinde yazar.",
        (
            "tests/test_planlayici.py::test_a_temel",
            "tests/test_degisken_dusu.py::test_bagimsiz_cozucuye_yakin",
        ),
    ),
    Formul(
        "EKO-NPV-01",
        "Net bugünkü değer",
        "NPV = Σ N_t / (1 + i)ᵗ",
        ("NPV", "Net bugünkü değer", "TL"),
        (
            ("i", "Reel iskonto oranı", "", GIRDI),
            ("n", "İşletme ömrü", "yıl", GIRDI),
            ("Y", "Yatırım toplamı", "TL", GIRDI),
        ),
        ("ekonomi.npv", "ekonomi.nakit_akisi"),
        "İskontolu nakit akışı",
        "0002-ekonomik-analiz.md",
        "Sabit fiyatlarla hesaplanır, kredi yoktur, her yıl aynı su ve fiyat tekrarlanır. N_t yılın vergi sonrası "
        "net akışıdır.",
        ("tests/test_ekonomi.py::test_npv_ve_lcoe_elle",),
    ),
    Formul(
        "EKO-LCOE-01",
        "Birim enerji maliyeti",
        "LCOE = Σ M_t / (1 + i)ᵗ ÷ Σ E_t / (1 + i)ᵗ",
        ("LCOE", "Birim enerji maliyeti", "TL/MWh"),
        (
            ("i", "Reel iskonto oranı", "", GIRDI),
            ("n", "İşletme ömrü", "yıl", GIRDI),
            ("Y", "Yatırım toplamı", "TL", GIRDI),
            ("S", "Sabit yıllık gider", "TL", GIRDI),
        ),
        ("ekonomi.degerlendir",),
        "İskontolu maliyetin iskontolu enerjiye oranı",
        "0002-ekonomik-analiz.md",
        "Vergi öncesidir. M_t yatırım, işletme ve yenileme gideridir; hurda değeri düşülür.",
        ("tests/test_ekonomi.py::test_npv_ve_lcoe_elle",),
    ),
)


def kayitlar() -> list[dict]:
    """Ekran için: kayıtların tamamı."""
    return [asdict(k) for k in KAYITLAR]


def iz(
    kaskat: Kaskat,
    seriler: list[dict],
    i: int,
    t: int,
    toplam_tl: float,
    ekonomi: dict | None = None,
) -> dict:
    """i. santralin t. adımında formüllerin girdileri, plandaki sonuç ve yerine koyunca çıkan değer.

    seriler: santral başına turbin, savak, hacim, guc, gelir, ustten ve varsa unite,
    farklı ünitelerde unite_debi (birimler plandaki gibi).
    Yalnız bu adımda çalışan formüller vardır."""
    senaryo, r = kaskat.santraller[i], seriler[i]
    s, m, dt = senaryo.santral, senaryo.santral.makine, senaryo.adim_saat
    q, unite = r["turbin"][t], r["unite"][t] if m else 1
    ilk = r["hacim"][t - 1] if t else senaryo.rezervuar.baslangic_hm3
    orta = (ilk + r["hacim"][t]) / 2
    satirlar = []

    def ekle(kimlik, sonuc, yerine, notu=None, olcek=0.0, denklem=None, **degerler):
        tutuyor = yerine is None or abs(sonuc - yerine) <= TOLERANS * max(
            abs(sonuc), abs(yerine), olcek
        )
        satirlar.append(
            {
                "kimlik": kimlik,
                "degerler": list(degerler.values()),
                "sonuc": sonuc,
                "yerine": yerine,
                "tutuyor": tutuyor,
                "not": notu,
                "denklem": denklem,  # kayıttaki denklemin yerine bu adımda başka dal çalıştıysa
            }
        )

    brut = senaryo.rezervuar.dusu(orta)
    if m and m.uniteler:
        if q > 0:
            _farkli_uniteler(ekle, senaryo, r, t, orta, brut)
    elif q > 0 and unite > 0:
        dusu, verim = dusu_ve_verim(s, q, unite, brut)
        sinirsiz = guc_mw(q, dusu, verim) if dusu > 0 and verim > 0 else 0.0
        sinir = guc_siniri_mw(s, unite)
        sinirli = brut is not None and brut > s.net_dusu_m  # makine.santral_gucu_mw ile aynı koşul
        kesildi = sinirli and santral_gucu_mw(s, q, unite, brut) < sinirsiz
        ekle(
            "HES-GUC-01",
            sinirsiz if kesildi else r["guc"][t],
            sinirsiz,
            ro=SU_YOGUNLUGU,
            g=YERCEKIMI,
            q=q,
            h=dusu,
            eta=verim,
        )
        ekle(
            "HES-GUC-02",
            r["guc"][t],
            min(sinirsiz, sinir) if sinirli else sinirsiz,
            ("Jeneratör sınırı gücü düşürdü." if kesildi else None)
            if sinirli
            else "Düşü modeldeki net düşünün üstüne çıkmadığı için jeneratör sınırı uygulanmaz.",
            denklem=None if sinirli else "P = P_h",
            ph=sinirsiz,
            ps=sinir if sinirli else None,
        )
        h0 = s.net_dusu_m if brut is None else brut
        kayip = m.boru_kaybi(q, s.turbin_maks_m3s) if m else 0.0
        kuyruk = _kuyruk(ekle, m, q)
        ekle("HES-DUSU-01", dusu, h0 - kayip - kuyruk, h0=h0, h=kayip, d=kuyruk)
        if brut is not None:
            _egri(ekle, senaryo.rezervuar.dusu_egrisi, orta, brut)
        if m:
            _kayip(ekle, m, q, s.turbin_maks_m3s)
        goreli = (
            m.goreli_verim(q / unite / (s.turbin_maks_m3s / m.unite_sayisi), s.net_dusu_m, h0)
            if m
            else 1.0
        )
        agirlik = m.su_agirligi_orani if m else 1.0
        ekle(
            "HES-VERIM-01",
            verim,
            min(1.0, s.verim * (1 - s.iletim_kaybi_orani) * goreli * agirlik),
            f"{unite} ünite çalışıyor, her biri tam yükünün %{deger(100 * q / unite / (s.turbin_maks_m3s / m.unite_sayisi))}'inde."
            if m
            else None,
            maks=s.verim,
            k=s.iletim_kaybi_orani,
            r=goreli,
            w=agirlik,
        )
    can = senaryo.can_suyu_m3s[t] if s.can_suyu_yolu == "baypas" else 0.0
    giris, ustten, savak = senaryo.giris_m3s[t], r["ustten"][t], r["savak"][t]
    ekle(
        "HES-SU-01",
        r["hacim"][t],
        ilk + 0.0036 * dt * (giris + ustten - q - savak - can),
        None
        if can or not senaryo.can_suyu_m3s[t]
        else "Can suyu türbinden veya savaktan geçer, ayrıca düşülmez.",
        # Yuvarlanan her seri dengeye kendi payını katar
        olcek=ilk + 0.0036 * dt * (ustten + q + savak),
        v1=ilk,
        dt=dt,
        qg=giris,
        qu=ustten,
        q=q,
        qs=savak,
        qc=can,
    )
    kollar = [b for b in kaskat.baglantilar if b.alt == i]
    if kollar:
        kaynaklar, notlar = [], []
        for b in kollar:
            ust, u, adim = kaskat.santraller[b.ust], seriler[b.ust], len(b.gecmis_birakilan_m3s)
            if t < adim:
                x, once = b.gecmis_birakilan_m3s[t], True
            else:
                x, once = u["turbin"][t - adim] + u["savak"][t - adim], False
                if ust.santral.can_suyu_yolu == "baypas":
                    x += ust.can_suyu_m3s[t - adim]
            kaynaklar.append(x)
            notlar.append(
                f"{ust.ad}: {deger(x)} m³/s, {deger(b.ulasim_saat)} saatlik yol"
                + (", dönemden önce bırakıldı" if once else "")
            )
        kaynak = math.fsum(kaynaklar)
        if len(kollar) == 1:
            notu = "Bu su dönem başlamadan önce bırakıldı." if once else None
            ekle("HES-KASKAT-01", ustten, kaynak, notu, tau=kollar[0].ulasim_saat, q=kaynak)
        else:  # her kolun kendi yol süresi vardır, tek süre yazılamaz
            ekle("HES-KASKAT-01", ustten, kaynak, ". ".join(notlar) + ".", tau=None, q=kaynak)
    onceki = (r["unite"][t - 1] if t else m.bastaki_unite) if m else 0
    guc, fiyat = r["guc"][t], senaryo.fiyat_tl_mwh[t]
    ortak = {"p": guc, "dt": dt, "ptf": fiyat}
    if m and m.uniteler:
        acma, durma, olaylar = _acma_kapama(m, r["unite_debi"], t)
        yerine = guc * dt * fiyat - acma - durma
        ekle("HES-GELIR-02", r["gelir"][t], yerine, olaylar, acma + durma, **ortak, a=acma, d=durma)
    else:
        acilan, gider = (max(0, unite - onceki), m.start_gideri_tl) if m else (0, 0.0)
        yerine = guc * dt * fiyat - acilan * gider
        ekle(
            "HES-GELIR-01", r["gelir"][t], yerine, olcek=acilan * gider, **ortak, n=acilan, c=gider
        )
    ekle("HES-PLAN-01", toplam_tl, None)
    if ekonomi and not ekonomi.get("hata"):
        g = ekonomi["girdi"]
        ortak = {"i": g["iskonto_orani"], "n": g["omur_yil"], "y": math.fsum(g["yatirim_tl"])}
        ekle("EKO-NPV-01", ekonomi["npv_tl"], None, **ortak)
        if ekonomi["lcoe_tl_mwh"] is not None:
            ekle("EKO-LCOE-01", ekonomi["lcoe_tl_mwh"], None, **ortak, s=g["sabit_gider_tl_yil"])
    sira = [k.kimlik for k in KAYITLAR]
    return {
        "santral": senaryo.ad,
        "zaman": senaryo.zamanlar[t].strftime("%d.%m %H:%M"),
        "satirlar": sorted(satirlar, key=lambda x: sira.index(x["kimlik"])),
    }


def _farkli_uniteler(ekle, senaryo, r: dict, t: int, orta: float, brut: float | None) -> None:
    """Ünitelerin kendi debi, verim ve sınırlarıyla güç; ünite başına sayılar notta yazar."""
    s, m = senaryo.santral, senaryo.santral.makine
    q, debiler = r["turbin"][t], r["unite_debi"][t]
    dusu, satirlar = net_dusu(s, q, brut), unite_satirlari(s, debiler, brut)
    calisan = [
        f"{u.kimlik}: Q = {deger(x)} m³/s, η = {deger(eta)}, P_h = {deger(ham)} MW, "
        + ("sınır yok" if sinir is None else f"P_s = {deger(sinir)} MW")
        + f", güç {deger(ham if sinir is None else min(ham, sinir))} MW"
        for u, x, (eta, ham, sinir) in zip(m.uniteler, debiler, satirlar, strict=True)
        if x > 0
    ]
    ekle(
        "HES-UNITE-01",
        r["guc"][t],
        math.fsum(ham if sinir is None else min(ham, sinir) for _, ham, sinir in satirlar),
        "; ".join(calisan) + ".",
        q=math.fsum(debiler),
        h=dusu,
        n=len(calisan),
    )
    h0 = s.net_dusu_m if brut is None else brut
    kayip = m.boru_kaybi(q, s.turbin_maks_m3s)
    kuyruk = _kuyruk(ekle, m, q)
    ekle("HES-DUSU-01", dusu, h0 - kayip - kuyruk, h0=h0, h=kayip, d=kuyruk)
    if brut is not None:
        _egri(ekle, senaryo.rezervuar.dusu_egrisi, orta, brut)
    _kayip(ekle, m, q, s.turbin_maks_m3s)


def _acma_kapama(m, unite_debi, t: int) -> tuple[float, float, str | None]:
    """Farklı ünitelerde bu adımın açma ve durdurma giderlerinin ayrı toplamları (TL)."""
    acma, durma, olaylar = 0.0, 0.0, []
    for j, u in enumerate(m.uniteler):
        once = unite_debi[t - 1][j] > 0 if t else u.baslangicta_calisiyor
        simdi = unite_debi[t][j] > 0
        if simdi and not once:
            acma += u.start_gideri_tl
            olaylar.append(f"{u.kimlik} açıldı ({deger(u.start_gideri_tl)} TL)")
        elif once and not simdi:
            durma += u.durdurma_gideri_tl
            olaylar.append(f"{u.kimlik} durdu ({deger(u.durdurma_gideri_tl)} TL)")
    return acma, durma, ", ".join(olaylar) + "." if olaylar else None


def _egri(ekle, egri, orta: float, dusu: float) -> None:
    ic = [(p, n) for p, n in pairwise(egri) if p[0] <= orta <= n[0]]
    if not ic:
        uc = egri[0] if orta < egri[0][0] else egri[-1]
        notu = "Göl eğrinin dışında; ara değer alınmaz, eğrinin ucundaki düşü kullanılır."
        degerler = {"v": orta, "va": uc[0], "a": uc[1], "vb": None, "b": None}
        ekle("HES-DUSU-02", dusu, uc[1], notu, denklem="H₀ = a", **degerler)
        return
    (va, a), (vb, b) = ic[0]
    yerine = a + (b - a) * (orta - va) / (vb - va)
    ekle("HES-DUSU-02", dusu, yerine, v=orta, va=va, a=a, vb=vb, b=b)


def _kuyruk(ekle, m, q: float) -> float:
    """Kuyruksuyunun yükselmesini hesap izine yazar ve verir; dere yoksa ve Pelton'da sıfır."""
    if m is None or m.dere is None or kuyruksuyundan_bagimsiz(m):
        return 0.0
    d, sonuc = m.dere, m.kuyruk_yukselmesi(q)

    def derinlik(debi):  # motordan ayrı çözüm: y = (Qn / B√S)^(3/5) (1 + 2y/B)^(2/5)
        y = taban = (debi * d.manning / (d.genislik_m * math.sqrt(d.egim))) ** 0.6
        for _ in range(200):
            y = taban * (1 + 2 * y / d.genislik_m) ** 0.4
        return y

    yerine = max(0.0, derinlik(q) - derinlik(d.ortalama_m3s))
    ekle(
        "HES-KUYRUK-01",
        sonuc,
        yerine,
        None if yerine else "Türbin debisi ortalama akışı geçmiyor.",
        olcek=d.derinlik(q),
        q=q,
        q0=d.ortalama_m3s,
        b=d.genislik_m,
        s=d.egim,
        n=d.manning,
    )
    return sonuc


def _kayip(ekle, m, q: float, tam: float) -> None:
    if m.boru_capi_m is None:
        if m.boru_kaybi_m:
            yerine = m.boru_kaybi_m * (q / tam) ** 2
            ekle(
                "HES-KAYIP-04",
                m.boru_kaybi(q, tam) - m.isale_kaybi(q),
                yerine,
                h=m.boru_kaybi_m,
                q=q,
                qt=tam,
            )
        return
    d, boy, puruz = m.boru_capi_m, m.boru_boyu_m, m.boru_puruzlulugu_mm
    k = kayiplar(q / m.boru_adedi, d, boy, puruz, m.yerel_kayip_k, m.su_sicakligi_c)
    v, f, re = k["hiz_m_s"], k["f"], k["reynolds"]
    yuk = v**2 / (2 * YERCEKIMI)
    ekle("HES-KAYIP-01", k["surtunme_m"], f * boy / d * yuk, f=f, L=boy, d=d, v=v, g=YERCEKIMI)
    if re >= TURBULANSLI:
        yerine = (-2 * math.log10(puruz / (1000 * 3.7 * d) + 2.51 / (re * math.sqrt(f)))) ** -2
        denklem = notu = None
    elif re <= LAMINER:
        yerine, denklem = 64 / re, "f = 64 / Re"
        notu = "Akış laminer; pürüzlülük sonucu etkilemez."
    else:
        f1, f2 = 64 / LAMINER, surtunme_katsayisi(TURBULANSLI, puruz / 1000 / d)
        yerine = f1 + (f2 - f1) * (re - LAMINER) / (TURBULANSLI - LAMINER)
        denklem = "f = f₁ + (f₂ − f₁) · (Re − 2300) / 1700"
        notu = (
            f"Laminer ile türbülanslı akış arasında geçiş: f₁ = 64 / 2300 = {deger(f1)}; "
            f"f₂ = {deger(f2)}, Colebrook-White denkleminin Re = 4000'deki değeri."
        )
    ekle("HES-KAYIP-02", f, yerine, notu, denklem=denklem, e=puruz, d=d, re=re)
    if m.yerel_kayip_k:
        ekle(
            "HES-KAYIP-03", k["yerel_m"], m.yerel_kayip_k * yuk, k=m.yerel_kayip_k, v=v, g=YERCEKIMI
        )


def deger(x: float | None) -> str:
    """Dört anlamlı basamaktan az vermez: 5.001 ile 5.0009 aynı görünmesin. None: kullanılmadı."""
    if x is None:
        return "kullanılmadı"
    if x == 0:
        return "0"
    if abs(x) < 1e-3:
        return f"{x:.4g}".replace(".", ",")
    basamak = max(0, 5 - len(str(int(abs(x)))))
    metin = f"{x:,.{basamak}f}"
    if "." in metin:
        metin = metin.rstrip("0").rstrip(".")
    return metin.replace(",", " ").replace(".", ",").replace(" ", ".")
