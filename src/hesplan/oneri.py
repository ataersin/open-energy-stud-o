"""Santral kurulurken yazılmayan değerleri, yazılanlardan hesaplar veya kabulle tahmin eder.

Her sonuç nereden geldiğini söyler: "siz" (yazıldı), "hesap" (yazılanlardan çıkan) veya "tahmin"
(kabule dayanan). Kurallar ve kaynaklar: docs/kararlar/0036-eksik-deger-onerileri.md
"""

import math

from hesplan.denetim import SenaryoHatasi, _sayi
from hesplan.turbin_secimi import TEPE_VERIM, TIP_SIRASI, aday

VERIM = 0.9  # türbin, jeneratör ve trafo birlikte, tam yükte
YENI_DEBI_KATI = 1.5  # yeni santralde türbin debisi / ortalama akış
MEVCUT_DEBI_KATI = 2.5  # çalışan santralde: yılın %40'ında tam güç
DUSU_VARSAYIMI_M = 100.0  # düşüyü gösteren hiçbir bilgi yoksa
DUSU_ORANI = 0.8  # net düşü / baraj yüksekliği
DEPO_GUN = 10  # göl hacmi yazılmadıysa: ortalama akışın bu kadar günlük suyu
DEPO_USSU = 2.5  # V vadide hacim, derinliğin bu üssüyle artar
SAPTIRMA_DUSUSU_M = 120.0  # bundan yüksek düşüde baraj değil, küçük bağlama ve uzun boru varsayılır
# Küçük santralde yüksek gövde pahalıdır: sınır 50 MW'ta 120 m, 10 MW'ta 30 m olacak biçimde güçle azalır
SAPTIRMA_MW, SAPTIRMA_USSU, EN_AZ_SAPTIRMA_M = 50.0, math.log(4) / math.log(5), 5.0
BAGLAMA_M = (3.0, 20.0)  # en alçak ve en yüksek bağlama
BAGLAMA_GUN = 1  # bağlama gölü yalnız gün içini dengeler
ILK_AKIS_MM = 230.0  # Türkiye ortalaması düzeyinde yıllık akış yüksekliği, kabul
TUTARLILIK = 0.15  # güç, düşü ve debi birlikte yazılınca kabul edilen fark

ALANLAR = {  # ad, birim
    "mw": ("Kurulu güç", "MW"),
    "dusu_m": ("Net düşü", "m"),
    "debi_m3s": ("Türbin debisi", "m³/s"),
    "akis_m3s": ("Yıllık ortalama akış", "m³/s"),
    "baraj_m": ("Baraj yüksekliği", "m"),
    "hacim_hm3": ("Göl hacmi (dolu)", "hm³"),
    "alan_km2": ("Göl alanı", "km²"),
}


def start_gideri_tl(unite_mw: float, kur_tl_usd: float) -> float:
    """Bir açma ve durdurmanın yaklaşık gideri: 150 + 10 x P(MW) dolar (Eliasson, 2006), +-%50.

    Aşınma, sargı ömrü, açılışta boşa giden su ve bakım payını birlikte kapsar.
    """
    for ad, x in (("Ünite gücü", unite_mw), ("Dolar kuru", kur_tl_usd)):
        _sayi(ad, x)
        if not x > 0:
            raise SenaryoHatasi(f"{ad} pozitif olmalı: {x}")
    return (150 + 10 * unite_mw) * kur_tl_usd


def saptirma_siniri_m(mw: float) -> float:
    """Bundan yüksek düşüyü baraj değil, bağlama ve boru sağlar sayılır."""
    sinir = SAPTIRMA_DUSUSU_M * (mw / SAPTIRMA_MW) ** SAPTIRMA_USSU
    return min(SAPTIRMA_DUSUSU_M, max(EN_AZ_SAPTIRMA_M, sinir))


def baglama_m(debi_m3s: float) -> float:
    """Suyu boruya çeviren bağlamanın kabul edilen yüksekliği: küçük dere için alçak."""
    return min(BAGLAMA_M[1], max(BAGLAMA_M[0], 2.5 * debi_m3s**0.4))


def turbin_tipi(debi_m3s: float, dusu_m: float, unite: int) -> str:
    """Düşünün alışılmış tipi; ünite debisi o tipe uymuyorsa uyanların en verimlisi."""
    ilk = "pelton" if dusu_m > 300 else "francis" if dusu_m > 35 else "kaplan"
    if not aday(ilk, debi_m3s / unite, dusu_m)["neden"]:
        return ilk
    uygun = [t for t in TIP_SIRASI if not aday(t, debi_m3s / unite, dusu_m)["neden"]]
    return max(uygun, key=TEPE_VERIM.__getitem__, default=ilk)


def _yaz(x: float) -> str:
    return f"{x:.1f}".replace(".", ",")


def _guc(debi, dusu):
    return 9.81 * debi * dusu * VERIM / 1000


def tamamla(yazilan: dict, yeni: bool, kur_tl_usd: float) -> dict:
    """`yazilan`daki boş (None) alanları doldurur.

    Dönüş: {"alanlar": {ad: {"deger", "kaynak", "neden"}}, "uyarilar": [metin],
    "unite_sayisi", "turbin_tipi", "start_gideri_tl"}
    """
    bilinmeyen = set(yazilan) - set(ALANLAR)
    if bilinmeyen:
        raise SenaryoHatasi(f"Bilinmeyen alan: {', '.join(sorted(bilinmeyen))}")
    v = {}
    for ad, x in yazilan.items():
        if x is None:
            continue
        _sayi(ALANLAR[ad][0], x)
        if not x > 0:
            raise SenaryoHatasi(f"{ALANLAR[ad][0]} sıfırdan büyük olmalı")
        v[ad] = {"deger": float(x), "kaynak": "siz", "neden": "Siz yazdınız."}
    if not {"mw", "debi_m3s", "akis_m3s"} & set(v):
        raise SenaryoHatasi(
            "Santralin büyüklüğü bilinmiyor. Güç, türbin debisi veya ortalama akıştan en az "
            "birini yazın; kalanını uygulama bulur."
        )

    def d(ad):
        return v[ad]["deger"] if ad in v else None

    def koy(ad, deger, kaynak, neden, girdiler=()):
        # Tahminden hesaplanan değer de tahmindir; kullanıcı onu ölçülmüş sanmasın
        kaba = [x for x in girdiler if v[x]["kaynak"] == "tahmin"]
        if kaba:
            adlar = " ve ".join(ALANLAR[x][0].lower() for x in kaba)
            kaynak, neden = "tahmin", f"{neden} Dayandığı {adlar} tahmindir."
        v[ad] = {"deger": float(f"{deger:.4g}"), "kaynak": kaynak, "neden": neden}

    kat = YENI_DEBI_KATI if yeni else MEVCUT_DEBI_KATI
    kat_metni = f"{kat:g}".replace(".", ",")
    guc_ve_dusu = "mw" in v and ("dusu_m" in v or "baraj_m" in v)
    if "debi_m3s" not in v and "akis_m3s" in v and not guc_ve_dusu:
        koy(
            "debi_m3s",
            kat * d("akis_m3s"),
            "tahmin",
            f"Ortalama akışın {kat_metni} katı kabul edildi.",
        )
    if "dusu_m" not in v:
        if {"mw", "debi_m3s"} <= set(v):
            koy(
                "dusu_m",
                d("mw") * 1000 / (9.81 * d("debi_m3s") * VERIM),
                "hesap",
                "Güç ve türbin debisinden hesaplandı.",
                ("mw", "debi_m3s"),
            )
        elif "baraj_m" in v:
            koy("dusu_m", DUSU_ORANI * d("baraj_m"), "tahmin", "Baraj yüksekliğinin %80'i.")
        else:
            koy(
                "dusu_m",
                DUSU_VARSAYIMI_M,
                "tahmin",
                "Düşüyü gösteren bilgi yok, 100 m varsayıldı. Çok kaba; önce bunu düzeltin.",
            )
    if "debi_m3s" not in v:
        koy(
            "debi_m3s",
            d("mw") * 1000 / (9.81 * d("dusu_m") * VERIM),
            "hesap",
            "Güç ve düşüden hesaplandı.",
            ("mw", "dusu_m"),
        )
    if "mw" not in v:
        koy(
            "mw",
            _guc(d("debi_m3s"), d("dusu_m")),
            "hesap",
            "9,81 × debi × düşü × 0,90 verim / 1000.",
            ("debi_m3s", "dusu_m"),
        )
    if "akis_m3s" not in v:
        koy(
            "akis_m3s",
            d("debi_m3s") / kat,
            "tahmin",
            f"Türbin debisi ortalama akışın {kat_metni} katı kabul edildi.",
        )
    dusu = d("dusu_m")
    depo_gun = DEPO_GUN
    if "baraj_m" not in v:
        sinir = saptirma_siniri_m(d("mw"))
        if dusu > sinir and "hacim_hm3" not in v and "alan_km2" not in v:
            # Sınırdan iki katına kadar barajdan bağlamaya kademeli geçilir: 1 m düşü farkı projeyi değiştirmesin
            pay = min(1.0, dusu / sinir - 1)
            koy(
                "baraj_m",
                (1 - pay) * dusu / DUSU_ORANI + pay * baglama_m(d("debi_m3s")),
                "tahmin",
                "Bu büyüklükte düşü genellikle küçük bir bağlama ve uzun boruyla elde edilir."
                if pay == 1
                else "Düşünün bir kısmını baraj, kalanını boru sağlar kabul edildi.",
            )
            depo_gun = DEPO_GUN ** (1 - pay) * BAGLAMA_GUN**pay
        else:
            koy(
                "baraj_m",
                min(250.0, max(3.0, dusu / DUSU_ORANI)),
                "tahmin",
                "Düşünün %80'ini barajın sağladığı kabul edildi.",
            )
    if "hacim_hm3" not in v:
        if "alan_km2" in v:
            koy(
                "hacim_hm3",
                d("alan_km2") * d("baraj_m") / DEPO_USSU,
                "tahmin",
                "Göl alanı ve baraj yüksekliğinden, V biçimli vadi kabulüyle.",
            )
        else:
            koy(
                "hacim_hm3",
                d("akis_m3s") * 0.0864 * depo_gun,
                "tahmin",
                f"Ortalama akışın {_yaz(depo_gun).removesuffix(',0')} günlük suyu kabul edildi.",
            )
    if "alan_km2" not in v:
        koy(
            "alan_km2",
            DEPO_USSU * d("hacim_hm3") / d("baraj_m"),
            "tahmin",
            "Hacim ve yükseklikten, V biçimli vadi kabulüyle.",
        )
    uyarilar = []
    beklenen = _guc(d("debi_m3s"), dusu)
    if abs(beklenen / d("mw") - 1) > TUTARLILIK:
        uyarilar.append(
            f"Yazdığınız düşü ve debi yaklaşık {_yaz(beklenen)} MW verir, siz {_yaz(d('mw'))} MW "
            "yazdınız. Hesap düşü ve debiyi kullanır."
        )
    if d("akis_m3s") > d("debi_m3s"):
        uyarilar.append(
            "Ortalama akış türbin debisinden büyük: suyun önemli bir kısmı savaktan akar."
        )
    mw = beklenen
    unite = 1 if mw < 1 else 4 if mw > 200 else 2
    return {
        "alanlar": {ad: v[ad] for ad in ALANLAR},
        "uyarilar": uyarilar,
        "unite_sayisi": unite,
        "turbin_tipi": turbin_tipi(d("debi_m3s"), dusu, unite),
        "start_gideri_tl": float(f"{start_gideri_tl(mw / unite, kur_tl_usd):.2g}"),
    }


def ilk_yukseklik_m(
    egri: list,
    dere_kotu_m: float,
    alan_km2: float,
    en_cok_m: float,
    akis_mm: float = ILK_AKIS_MM,
) -> int:
    """Haritada yeni konan barajın ilk yüksekliği: göl, bir yılda gelen suyun onda birini aşmasın.

    Yer yeni seçildiğinde akış henüz hesaplanmamıştır; akis_mm havzanın yıllık ortalamasıdır. egri: artan
    [[kot m, hacim hm3, ...]]. En az 5 m, en çok `en_cok_m`.
    """
    sinir = 0.1 * akis_mm / 1000 * alan_km2
    uygun = [n[0] - dere_kotu_m for n in egri if n[1] <= sinir]
    return int(max(5, min(en_cok_m, math.floor(max(uygun, default=5)))))
