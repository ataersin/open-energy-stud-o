"""Bağımsız kıyas tablosu: her satırın beklenen değeri elle hesaplanmıştır (gerekçe sütunu).

Tabloyu yenilemek için: `uv run python tests/test_kiyas.py`. Beklenen değer, tolerans ve gerekçe
docs/kiyas-tablosu.md ile aynı değilse test kalır. Bu tablo saha doğrulaması değildir.
"""

import functools
from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path

import numpy as np
import pytest

from hesplan import fizibilite
from hesplan.havza import hat_kaybi
from hesplan.kaskat import Baglanti, Kaskat, simule_kaskat
from hesplan.makine import Makine, boru_kaybi_m, kurulu_guc_mw, net_guc_mw, santral_gucu_mw
from hesplan.planlayici import CozumYok, planla, planla_kaskat
from hesplan.senaryo import Rezervuar, Santral, senaryo_oku
from hesplan.simulator import simule_et

KOK = Path(__file__).parent.parent
BELGE = KOK / "docs" / "kiyas-tablosu.md"
SAYISAL = (
    1e-6  # oran; tek işlem dizisinde yuvarlama 1e-12, çözücünün uygunluk payı 1e-7 düzeyindedir
)


@dataclass(frozen=True)
class Kiyas:
    konu: str
    beklenen: float
    birim: str
    tolerans: float  # beklenenin oranı; beklenen 0 ise birimin kendisi
    gerekce: str
    hesap: Callable[[], float]


def senaryo(santral, giris, can=0.0, fiyat=2000.0, hacim=(5, 5, 5), n=24, adim_saat=1.0, **rez):
    def seri(x):
        return tuple(map(float, x)) if hasattr(x, "__len__") else (float(x),) * n

    ornek = senaryo_oku(KOK / "ornekler" / "tek_santral.json")
    return replace(
        ornek,
        adim_saat=adim_saat,
        santral=santral,
        rezervuar=Rezervuar(*hacim, **rez),
        giris_m3s=seri(giris),
        can_suyu_m3s=seri(can),
        fiyat_tl_mwh=seri(fiyat),
    )


# ---- 1. Tek santral ve 3. iki santral (ChatGPT'nin #40 yorumundaki referanslar) ----
UST = Santral(50, 0.90, 8)
ALT = Santral(30, 0.85, 12)


@functools.cache
def tek(n=24, adim_saat=1.0):
    return planla(senaryo(UST, 10, 2, n=n, adim_saat=adim_saat))


@functools.cache
def iki():
    ust, alt = senaryo(UST, 10, 2), senaryo(ALT, 3, 1)
    return planla_kaskat(Kaskat("kıyas", (ust, alt), (Baglanti(1, (10.0,)),)))


def cikan_m3():
    alt = iki().santraller[1]
    return 3600 * (sum(alt.turbin_m3s) + sum(alt.savak_m3s) + 24 * 1)


@functools.cache
def darbe():
    """Üst santral 5. saatte 20, öteki saatlerde 10 m3/s bırakır; su altta 3 saat sonra görünür."""
    akis = [10.0] * 24
    akis[5] = 20.0
    ust = senaryo(Santral(50, 0.9, 30), akis)
    alt = senaryo(Santral(30, 0.85, 40), 0)
    k = Kaskat("darbe", (ust, alt), (Baglanti(3, (10.0,) * 3),))
    return simule_kaskat(k, [(akis, [0.0] * 24), ([10.0] * 24, [0.0] * 24)])


# ---- Düşü, kayıp, verim, güç ----
def degisken_dusu():
    # Düşü 0-10 hm3 arasında 40 m'den 60 m'ye doğrusal; sınır 60 m'deki güç olduğundan kesmez
    s = senaryo(
        Santral(60, 0.9, 10), 0, hacim=(0, 10, 5), son_min_hm3=0, dusu_egrisi=((0, 40), (10, 60))
    )
    return simule_et(s, [10] * 24, [0] * 24).enerji_mwh


OZEL = Makine("ozel", 2, verim_egrisi=((0.4, 0.6), (0.8, 0.9), (1, 0.8)), boru_kaybi_m=8)
AGIR = Santral(100, 0.95, 10, makine=Makine("sabit", su_agirligi_orani=1.1), iletim_kaybi_orani=0.1)

# ---- Sınır durumları ----
KUCUK = Santral(50, 0.9, 8)


@functools.cache
def negatif():
    return planla(senaryo(KUCUK, 5, fiyat=-100))


@functools.cache
def tasan():
    return planla(senaryo(KUCUK, 30))


@functools.cache
def akissiz():
    return planla(senaryo(KUCUK, 0))


# ---- Fizibilite ile saatlik motor: aynı girdi ----
BICIM = np.repeat(fizibilite.yil_fiyati(None, 1000)[0].mean(axis=0).reshape(8, 3).mean(axis=1), 3)


@functools.cache
def eslesen(tip, unite, oran, duz):
    """(saatlik MW, saatlik TL/sa, yıllık MW, yıllık TL/sa). Akış sabit, her gün aynı fiyat; göl
    büyük ve düşü sabit. Saatlik planda gün sonu hacmi başa eşittir, yıllık plan da döngüseldir."""
    fiyat, q = np.full(24, 1000.0) if duz else BICIM, 40 * oran
    alanlar = {"turbin_tipi": tip, "unite_sayisi": unite, "boru_kaybi_m": 3.0}
    s = Santral(60, 0.9, 40, makine=Makine(**alanlar))
    saatlik = planla(senaryo(s, q, fiyat=fiyat, hacim=(0, 50, 25)))
    g = {
        "santral": {"net_dusu_m": 60, "verim": 0.9, "turbin_maks_m3s": 40, "makine": alanlar},
        "rezervuar": {"min_hm3": 0, "maks_hm3": 50},
    }
    o = fizibilite._oku(g)
    egri = fizibilite._guc_veya_hata(o, g)
    plan = fizibilite._yil_plani(
        40, g["rezervuar"], np.full(365, q), np.zeros(365), np.tile(fiyat, (365, 1)), egri=egri
    )
    mwh, tl = fizibilite._aylik(plan, egri.uret(plan))
    return saatlik.enerji_mwh / 24, saatlik.gelir_tl / 24, mwh.sum() / 8760, tl.sum() / 8760


def oran(tip, unite, yuk, duz, i):
    e = eslesen(tip, unite, yuk, duz)
    return e[2 + i] / e[i]


TEK = "Q = 10 - 2 = 8; 9,81 x 8 x 50 x 0,90 / 1000"
ALT_GUC = "Alt: Q = 3 + 10 - 1 = 12; 9,81 x 12 x 30 x 0,85 / 1000 = 3,00186"
ESLES = "Aynı akış, kayıp, ünite ve fiyat; oran 1 olmalı"
KIYASLAR = [
    Kiyas("Tek santral, güç", 3.5316, "MW", SAYISAL, TEK, lambda: tek().guc_mw[0]),
    Kiyas("Tek santral, enerji", 84.7584, "MWh", SAYISAL, "3,5316 x 24", lambda: tek().enerji_mwh),
    Kiyas("Tek santral, gelir", 169516.8, "TL", SAYISAL, "84,7584 x 2000", lambda: tek().gelir_tl),
    Kiyas(
        "Tek santral, türbin suyu",
        691200,
        "m³",
        SAYISAL,
        "8 x 86400; giren 864000 - can suyu 172800",
        lambda: 3600 * sum(tek().turbin_m3s),
    ),
    Kiyas(
        "Aynı örnek, 96 adet 15 dakika",
        169516.8,
        "TL",
        SAYISAL,
        "Girdi sabitken adım boyu sonucu değiştirmez",
        lambda: tek(96, 0.25).gelir_tl,
    ),
    Kiyas(
        "İki santral, güç",
        6.53346,
        "MW",
        SAYISAL,
        f"Üst 3,5316. {ALT_GUC}",
        lambda: sum(s.guc_mw[7] for s in iki().santraller),
    ),
    Kiyas(
        "İki santral, enerji",
        156.80304,
        "MWh",
        SAYISAL,
        "6,53346 x 24",
        lambda: iki().enerji_mwh,
    ),
    Kiyas(
        "İki santral, gelir",
        313606.08,
        "TL",
        SAYISAL,
        "156,80304 x 2000",
        lambda: iki().gelir_tl,
    ),
    Kiyas(
        "İki santral, dönem sonunda yoldaki su",
        36000,
        "m³",
        SAYISAL,
        "10 m³/s x 1 saat x 3600",
        lambda: 1e6 * iki().yolda_son_hm3[0],
    ),
    Kiyas(
        "İki santral, sistemden çıkan su",
        1123200,
        "m³",
        SAYISAL,
        "Giren (10 + 3) x 86400; hacim ve yoldaki su değişmez",
        cikan_m3,
    ),
    Kiyas(
        "Darbeli akış, 3 saat gecikme: 8. saatte gelen",
        20,
        "m³/s",
        SAYISAL,
        "5. saatte bırakılan 20, 5 + 3 = 8. saatte görünür",
        lambda: darbe().ustten_gelen_m3s[1][8],
    ),
    Kiyas(
        "Darbeli akış: 7. ve 9. saatte gelen toplam",
        20,
        "m³/s",
        SAYISAL,
        "Darbenin iki yanı 10 + 10; darbe yayılmaz",
        lambda: darbe().ustten_gelen_m3s[1][7] + darbe().ustten_gelen_m3s[1][9],
    ),
    Kiyas(
        "Darbeli akış: altta biriken su",
        36000,
        "m³",
        SAYISAL,
        "(20 - 10) x 3600; alt hep 10 m³/s bırakır",
        lambda: 1e6 * (darbe().santraller[1].son_hacim_hm3 - 5),
    ),
    Kiyas(
        "Değişken düşü, 24 saat 10 m³/s",
        104.1172186,
        "MWh",
        SAYISAL,
        "Ortalama hacim 5 - 0,036 x 12 = 4,568 hm³; düşü 40 + 2 x 4,568 = 49,136 m; "
        "9,81 x 10 x 49,136 x 0,9 x 24 / 1000",
        degisken_dusu,
    ),
    Kiyas(
        "Cebri boru kaybı (Darcy-Weisbach ve yerel)",
        5.01553,
        "m",
        1e-3,
        "20 m³/s, çap 2,5 m, boy 800 m, pürüz 0,5 mm, K 1,5, 20 °C (ν = 1,004e-6 m²/s): "
        "hız 4,0744 m/s; Colebrook kökü ikiye bölmeyle; tolerans ν'nün yuvarlanmasından",
        lambda: boru_kaybi_m(20, 2.5, 800, 0.5, 1.5, 20),
    ),
    Kiyas(
        "Ünite verimi, 2 üniteden 1'i %60 yükte",
        4.382716,
        "MW",
        SAYISAL,
        "Q = 6 / 20: kayıp 8 x 0,3² = 0,72 m; verim eğrisi 0,75, en iyisi 0,9 olduğundan "
        "0,9 x 0,75 / 0,9; 9,81 x 6 x (100 - 0,72) x 0,75 / 1000",
        lambda: santral_gucu_mw(Santral(100, 0.9, 20, makine=OZEL), 6, 1),
    ),
    Kiyas(
        "İletim kaybı",
        0.0223422,
        "oran",
        1e-5,
        "10 MW, 34,5 kV, 20 km, 0,12 ohm/km, cos φ 0,95: I = 176,156 A; 3 I² R / P",
        lambda: hat_kaybi(10, 20, 34.5),
    ),
    Kiyas(
        "Hesaplanan en büyük güç",
        9.81,
        "MW",
        SAYISAL,
        "9,81 x 10 x 100 x 0,95 x 1,1: verim x ağırlık 1,045, motor 1'de keser",
        lambda: kurulu_guc_mw(AGIR),
    ),
    Kiyas(
        "Hesaplanan en büyük net güç",
        9.226305,
        "MW",
        SAYISAL,
        "9,81 x 10 x 100 x 0,95 x 1,1 x (1 - 0,10) / 1000",
        lambda: net_guc_mw(AGIR),
    ),
    Kiyas(
        "Negatif fiyat, enerji",
        0,
        "MWh",
        1e-6,
        "-100 TL/MWh'te üretmek zarardır, su savaklanır",
        lambda: negatif().enerji_mwh,
    ),
    Kiyas(
        "Dolu göle fazla su, savak",
        1.9008,
        "hm³",
        SAYISAL,
        "(30 - 8) x 86400 / 1e6",
        lambda: tasan().savak_hm3,
    ),
    Kiyas(
        "Sıfır akış, enerji", 0, "MWh", 1e-6, "Son hacim başa eşit", lambda: akissiz().enerji_mwh
    ),
]
KIYASLAR += [
    Kiyas(
        f"Fizibilite / saatlik motor, {ad}, {unite} ünite, akış %{100 * yuk:.0f}, "
        f"{'düz' if duz else 'gün içi değişen'} fiyat, {'gelir' if i else 'enerji'}",
        1,
        "oran",
        1e-3 if i or duz else 5e-3,
        ESLES
        if i or duz
        else f"{ESLES}. İki çözüm aynı gelire farklı su dağılımıyla ulaşabildiği için pay geniş",
        functools.partial(oran, tip, unite, yuk, duz, i),
    )
    for ad, tip, unite, yuk in (
        ("Francis", "francis", 2, 0.35),
        ("Kaplan", "kaplan", 1, 0.7),
        ("sabit verim", "sabit", 1, 0.35),
        ("Francis", "francis", 2, 1.0),
    )
    for duz, i in ((True, 0), (False, 0), (False, 1))
]


@pytest.mark.parametrize("k", KIYASLAR, ids=lambda k: k.konu)
def test_kiyas(k):
    if k.beklenen:
        assert k.hesap() == pytest.approx(k.beklenen, rel=k.tolerans)
    else:
        assert abs(k.hesap()) <= k.tolerans


def test_kurak_donemde_uydurma_plan_verilmez():
    # Göl en azda, gelen 1 m3/s, bırakılması zorunlu can suyu 2 m3/s
    with pytest.raises(CozumYok):
        planla(senaryo(KUCUK, 1, 2, hacim=(5, 8, 5)))


def test_kanitlanmis_en_iyi_ile_yaklasik_ayrilir():
    # Doğrusal modelde çözücü kanıtlar; ünite açma kapamada yalnız üst sınır verilir
    dogrusal = iki()
    assert dogrusal.en_iyi and dogrusal.ust_sinir_tl is None
    uniteli = senaryo(replace(KUCUK, makine=Makine("francis", 2)), 5, hacim=(2, 8, 5))
    sonuc = planla_kaskat(Kaskat("üniteli", (uniteli,)))
    assert not sonuc.en_iyi
    assert sonuc.gelir_tl <= sonuc.ust_sinir_tl * (1 + 1e-9)


def _sayi(x):
    return f"{x:.8g}".replace(".", ",")


def tablo(gercek=True) -> list[str]:
    satirlar = []
    for k in KIYASLAR:
        pay = f"%{_sayi(100 * k.tolerans)}" if k.beklenen else f"{_sayi(k.tolerans)} {k.birim}"
        satirlar.append(
            f"| {k.konu} | {_sayi(k.beklenen)} | {_sayi(k.hesap()) if gercek else ''} | {k.birim} "
            f"| {pay} | {k.gerekce} |"
        )
    return satirlar


def test_belge_tabloyla_ayni():
    """Gerçekleşen sütunu dışında (son basamak işletim sistemine göre değişebilir)."""

    def sade(satir):
        h = satir.split(" | ")
        return h[:2] + h[3:]

    belge = [x for x in BELGE.read_text(encoding="utf-8").splitlines() if x.startswith("| ")]
    assert [sade(x) for x in belge[2:]] == [sade(x) for x in tablo(gercek=False)]


if __name__ == "__main__":
    metin = BELGE.read_text(encoding="utf-8").splitlines()
    ilk = metin.index("| --- | --- | --- | --- | --- | --- |") + 1
    son = next((i for i in range(ilk, len(metin)) if not metin[i].startswith("| ")), len(metin))
    BELGE.write_text("\n".join(metin[:ilk] + tablo() + metin[son:]) + "\n", encoding="utf-8")
