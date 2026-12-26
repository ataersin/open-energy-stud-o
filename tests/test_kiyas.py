"""Bağımsız kıyas tablosu: her satırın beklenen değeri elle hesaplanmıştır (gerekçe sütunu).

Tabloyu yenilemek için: `uv run python tests/test_kiyas.py`. Beklenen değer, tolerans ve gerekçe
docs/kiyas-tablosu.md ile aynı değilse test kalır. Bu tablo saha doğrulaması değildir.
"""

import functools
import itertools
from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path

import numpy as np
import pytest

from hesplan import fizibilite, masa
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


@functools.cache
def kollu():
    """İki kol 1 ve 2 saatte aynı santralde birleşir."""
    a, b, alt = (
        senaryo(UST, 10, 2),
        senaryo(UST, 10, 2),
        senaryo(replace(ALT, turbin_maks_m3s=25), 3, 1),
    )
    yollar = (Baglanti(1, (10.0,), 0, 2), Baglanti(2, (10.0,) * 2, 1, 2))
    return planla_kaskat(Kaskat("kıyas", (a, b, alt), yollar))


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


def ikisi(alanlar, q, fiyat, dusu=60, **ek):
    """Aynı santrali iki motora verir: ((saatlik MW, TL/sa), (yıllık MW, TL/sa)). Akış sabit, her gün
    aynı fiyat; göl büyük (0-50 hm³), düşü sabit. Saatlik planda gün sonu hacmi başa eşittir, yıllık
    plan da döngüseldir."""
    s = Santral(dusu, 0.9, 40, makine=Makine(**alanlar), **ek)
    saatlik = planla(senaryo(s, q, fiyat=fiyat, hacim=(0, 50, 25)))
    g = {
        "santral": {"net_dusu_m": dusu, "verim": 0.9, "turbin_maks_m3s": 40, "makine": alanlar}
        | ek,
        "rezervuar": {"min_hm3": 0, "maks_hm3": 50},
    }
    return (saatlik.enerji_mwh / 24, saatlik.gelir_tl / 24), yillik(g, q, 0, fiyat)


def yillik(g, q, can, fiyat):
    o = fizibilite._oku(g)
    egri = fizibilite._guc_veya_hata(o, g)
    plan = fizibilite._yil_plani(
        o["debi"],
        g["rezervuar"],
        np.full(365, float(q)),
        np.full(365, float(can)),
        np.tile(np.broadcast_to(fiyat, 24), (365, 1)),
        egri=egri,
        santral=g["santral"],
    )
    mwh, tl = fizibilite._aylik(plan, egri.uret(plan))
    return mwh.sum() / 8760, tl.sum() / 8760


@functools.cache
def farklar(tip):
    """Bir türbin tipinin 12 durumu, iki fiyatla: [enerji farkı, gelir farkı] oranları."""
    dusu, sonuc = 300 if tip == "pelton" else 60, {}
    for unite, yuk, kayip, duz in itertools.product((1, 2), (0.35, 0.7, 1.0), (0, 0.05), (1, 0)):
        alanlar = {"turbin_tipi": tip, "unite_sayisi": unite, "boru_kaybi_m": kayip * dusu}
        a, b = ikisi(alanlar, 40 * yuk, np.full(24, 1000.0) if duz else BICIM, dusu)
        sonuc[unite, yuk, kayip, duz] = [abs(y / x - 1) for x, y in zip(a, b, strict=True)]
    return sonuc


def en_cok(tip, duz, i):
    return max(x[i] for k, x in farklar(tip).items() if k[3] == duz)


def agir(iletim, i):
    """Verimi motorun 1 sınırına dayanan santral; iletim kaybı sınırdan önce çarpılır."""
    makine = {"turbin_tipi": "sabit", "su_agirligi_orani": 1.1}
    g = {
        "santral": {"net_dusu_m": 100, "verim": 0.95, "turbin_maks_m3s": 10, "makine": makine}
        | {"iletim_kaybi_orani": iletim},
        "rezervuar": {"min_hm3": 5, "maks_hm3": 5},
    }
    return 8760 * yillik(g, 10, 0, 2000)[i]


def can_turbinden(i):
    s = Santral(50, 0.9, 10, can_suyu_yolu="turbin")
    if i == 0:
        return planla(senaryo(s, 10, 2)).guc_mw[0]
    alanlar = {"net_dusu_m": 50, "verim": 0.9, "turbin_maks_m3s": 10, "can_suyu_yolu": "turbin"}
    g = {"santral": alanlar, "rezervuar": {"min_hm3": 5, "maks_hm3": 5}}
    return yillik(g, 10, 2, 2000)[0]


TEK = "Q = 10 - 2 = 8; 9,81 x 8 x 50 x 0,90 / 1000"
ALT_GUC = "Alt: Q = 3 + 10 - 1 = 12; 9,81 x 12 x 30 x 0,85 / 1000 = 3,00186"
ESLES = "1-2 ünite, akış %35-70-100, boru kaybı düşünün %0 ve %5'i: 12 durum; fark olmamalı"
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
        "İki kol birleşiyor, güç",
        12.56661,
        "MW",
        SAYISAL,
        "2 x 3,5316; alt: Q = 3 + 10 + 10 - 1 = 22; 9,81 x 22 x 30 x 0,85 / 1000 = 5,50341",
        lambda: sum(s.guc_mw[7] for s in kollu().santraller),
    ),
    Kiyas(
        "İki kol birleşiyor, gelir",
        603197.28,
        "TL",
        SAYISAL,
        "12,56661 x 24 x 2000",
        lambda: kollu().gelir_tl,
    ),
    Kiyas(
        "İki kol birleşiyor, dönem sonunda yoldaki su",
        108000,
        "m³",
        SAYISAL,
        "10 m³/s x (1 + 2) saat x 3600",
        lambda: 1e6 * sum(kollu().yolda_son_hm3),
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
        "Yıllık plan, verim sınırı, iletim kaybı yok",
        85935.6,
        "MWh",
        SAYISAL,
        "0,95 x 1,1 = 1,045, sınır 1; 9,81 MW x 8760",
        lambda: agir(0.0, 0),
    ),
    Kiyas(
        "Yıllık plan, verim sınırı, iletim kaybı %10",
        80822.4318,
        "MWh",
        SAYISAL,
        "0,95 x 1,1 x 0,9 = 0,9405; 9,226305 MW x 8760",
        lambda: agir(0.1, 0),
    ),
    Kiyas(
        "Aynı durum, gelir",
        161644863.6,
        "TL",
        SAYISAL,
        "80822,4318 x 2000",
        lambda: agir(0.1, 1),
    ),
    *(
        Kiyas(
            f"Can suyu türbinden geçebilir, {ad}",
            4.4145,
            "MW",
            SAYISAL,
            "Gelen 10 m³/s'nin tamamı türbinden: 9,81 x 10 x 50 x 0,9 / 1000",
            functools.partial(can_turbinden, i),
        )
        for i, ad in enumerate(("saatlik", "yıllık"))
    ),
]
KIYASLAR += [
    Kiyas(
        f"Yıllık ve saatlik plan, {ad}, {'düz' if duz else 'gün içi değişen'} fiyat, en büyük "
        f"{'gelir' if i else 'enerji'} farkı",
        0,
        "oran",
        1e-3 if i or duz else 5e-3,
        ESLES
        if i or duz
        else f"{ESLES}. İki plan aynı gelire farklı yüklerle ulaşabildiği için pay geniş",
        functools.partial(en_cok, tip, duz, i),
    )
    for ad, tip in (
        ("Francis", "francis"),
        ("Kaplan", "kaplan"),
        ("Pelton", "pelton"),
        ("sabit verim", "sabit"),
    )
    for duz, i in ((1, 0), (0, 0), (0, 1))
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
    return f"{x:.0f}" if abs(x) >= 1e6 else f"{x:.8g}".replace(".", ",")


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
    """Gerçekleşen sütunu, son basamak işletim sistemine göre değişebildiği için toleransla."""

    def sade(satir):
        h = satir.split(" | ")
        return h[:2] + h[3:]

    belge = [x for x in BELGE.read_text(encoding="utf-8").splitlines() if x.startswith("| ")][2:]
    assert [sade(x) for x in belge] == [sade(x) for x in tablo(gercek=False)]
    for k, satir in zip(KIYASLAR, belge, strict=True):
        yazan = float(satir.split(" | ")[2].replace(",", "."))
        assert yazan == pytest.approx(k.hesap(), abs=k.tolerans * (abs(k.beklenen) or 1)), k.konu


def test_yillik_planda_savak_siniri():
    # Gelen 12, türbin 10 m3/s, göl hacmi sabit: 2 m3/s savaklanmalı
    def plan(savak):
        s = {"net_dusu_m": 50, "verim": 0.9, "turbin_maks_m3s": 10, "savak_maks_m3s": savak}
        return yillik({"santral": s, "rezervuar": {"min_hm3": 5, "maks_hm3": 5}}, 12, 0, 2000)

    for sinir in (None, 2):
        assert plan(sinir)[0] == pytest.approx(4.4145)
    with pytest.raises(fizibilite.SavakYetmez, match="Savak kapasitesi"):
        plan(0)


def test_verimi_dusen_turbin_yine_de_tam_debiyi_gecirir():
    # Güç %62,5 yükte tepe yapar; savak yoksa gelen 10 m3/s'nin hepsi yine türbinden geçmelidir
    makine = {"turbin_tipi": "ozel", "verim_egrisi": [[0.4, 0.9], [0.5, 0.9], [1, 0.3]]}
    s = {"net_dusu_m": 100, "verim": 0.9, "turbin_maks_m3s": 10, "savak_maks_m3s": 0}
    g = {"santral": s | {"makine": makine}, "rezervuar": {"min_hm3": 5, "maks_hm3": 5}}
    yil = yillik(g, 10, 0, 2000)[0]
    # 9,81 x 10 x 100 x 0,3 / 1000 = 2,943 MW; yılda 25780,68 MWh
    assert 8760 * yil == pytest.approx(25780.68)
    saat = planla(senaryo(Santral(**s, makine=Makine(**makine)), 10))
    assert saat.enerji_mwh / 24 == pytest.approx(2.943)
    # Savak serbestken fazla su güç düşürmesin diye savaklanır; tepe 9,81 x 6,25 x 100 x 0,75 / 1000
    g["santral"] = g["santral"] | {"savak_maks_m3s": None}
    assert yillik(g, 10, 0, 2000)[0] == pytest.approx(4.5984375, rel=1e-3)


def test_eksi_fiyatta_yillik_plan_saatlikle_ayni():
    # Göl sabit, savak yok: su zorunlu olarak türbinden geçer. 8,829 MW x -100 = -882,9 TL/sa
    s = {"net_dusu_m": 100, "verim": 0.9, "turbin_maks_m3s": 10, "savak_maks_m3s": 0}
    g = {"santral": s, "rezervuar": {"min_hm3": 5, "maks_hm3": 5}}
    saat = planla(senaryo(Santral(**s), 10, fiyat=-100))
    assert saat.gelir_tl / 24 == pytest.approx(-882.9)
    assert yillik(g, 10, 0, -100) == pytest.approx((8.829, -882.9))
    g["santral"] = s | {"savak_maks_m3s": None}  # savak serbestse üretilmez
    assert yillik(g, 10, 0, -100) == pytest.approx((0, 0), abs=1e-6)
    gecmis = {"ilk_gun": "2026-01-01T00:00+03:00", "fiyat_tl_mwh": [-100.0] * 24 * 14}
    assert fizibilite.yil_fiyati(gecmis, None)[0] == pytest.approx(-100)
    aylik = np.array([-50, 100, 30, -80, 0, 10, 20, 30, 40, 50, 60, 70.0])  # ay ortalaması korunur
    gunluk = fizibilite._aydan_gune(aylik)
    assert [gunluk[fizibilite.AY == ay].mean() for ay in range(12)] == pytest.approx(aylik)


@pytest.mark.parametrize("dusu", [None, [[0, 100], [1, 100]]])
def test_eksi_fiyatta_su_az_enerjiyle_gecirilir(dusu):
    # Eğri (0,0), (5,5), (10,6); üç saatlik fiyatlar -100 ve -200, her blokta 5 m3/s gelir. En iyisi
    # bütün suyu -100'de tam yükte geçirmek: 6 MW x 3 saat x -100 = -1800 TL
    egri = fizibilite._Guc(
        6, 100, 100, np.array([0, 5, 10.0]), np.array([0, 5, 6.0]), np.full(3, 100.0)
    )
    plan = fizibilite._yil_plani(
        10,
        {"min_hm3": 0, "maks_hm3": 1},
        np.full(365, 5.0),
        np.zeros(365),
        np.tile([-100.0] * 3 + [-200.0] * 3, (365, 4)),
        dusu,
        egri=egri,
        santral={"savak_maks_m3s": 0},
    )
    assert plan["debi"][:2] == pytest.approx([10, 0], abs=1e-6)
    assert fizibilite._aylik(plan, egri.uret(plan))[1].sum() == pytest.approx(-1800 * 4 * 365)


def test_eksi_fiyatta_verimsiz_yuk_secilir():
    # Verim %40 yükte 0,3, tam yükte 0,9. Gelen 4 m3/s'yi sürekli %40 yükte geçirmek en az zarar:
    # 9,81 x 4 x 100 x 0,3 / 1000 = 1,1772 MW; yılda 10312,272 MWh ve -1.031.227,2 TL
    makine = {"turbin_tipi": "ozel", "verim_egrisi": [[0.4, 0.3], [1, 0.9]]}
    s = {"net_dusu_m": 100, "verim": 0.9, "turbin_maks_m3s": 10, "savak_maks_m3s": 0}
    g = {"santral": s | {"makine": makine}, "rezervuar": {"min_hm3": 0, "maks_hm3": 1}}
    mw, tl = yillik(g, 4, 0, -100)
    assert 8760 * mw == pytest.approx(10312.272)
    assert 8760 * tl == pytest.approx(-1031227.2)
    # Bakımda kalan ünitenin alt zarfı: 2 ünitenin 1'i açıkken en çok 5 m3/s geçer
    egri = fizibilite._guc(
        fizibilite._oku(g),
        10,
        None,
        {"santral": s | {"makine": makine | {"unite_sayisi": 2}}},
        1,
    )
    # Açık ünite %40 yükte (2 m3/s): 9,81 x 2 x 100 x 0,3 / 1000
    assert np.interp(2, *egri.alt) == pytest.approx(0.5886)
    assert egri.alt[0][-1] == pytest.approx(5)


def test_bakimda_kapali_unitenin_verimi_kullanilmaz():
    # İki eş 10 m3/s ünite, verim %50 yükte 0,9, %100 yükte 0,6; toplam 10 m3/s, düşü 100 m
    makine = {
        "turbin_tipi": "ozel",
        "unite_sayisi": 2,
        "verim_egrisi": [[0.4, 0.9], [0.5, 0.9], [1, 0.6]],
    }
    s = {"net_dusu_m": 100, "verim": 0.9, "turbin_maks_m3s": 20, "makine": makine}
    g = {"santral": s, "rezervuar": {"min_hm3": 5, "maks_hm3": 5}}
    o = fizibilite._oku(g)
    hepsi, tek_unite = fizibilite._guc_veya_hata(o, g), fizibilite._guc(o, 20, None, g, 1)
    assert np.interp(10, hepsi.debi, hepsi.guc) == pytest.approx(8.829)
    assert np.interp(10, tek_unite.debi, tek_unite.guc) == pytest.approx(5.886)
    motor = Santral(100, 0.9, 20, makine=Makine(**makine))
    assert santral_gucu_mw(motor, 10, 2) == pytest.approx(8.829)
    assert santral_gucu_mw(motor, 10, 1) == pytest.approx(5.886)

    # Yıllık plan: bakım günlerinde 5,886 MW, öteki günlerde 8,829 MW
    kapali = np.zeros(365 * 8, bool)
    kapali[80:192] = True  # 14 gün
    plan = fizibilite._yil_plani(
        20,
        g["rezervuar"],
        np.full(365, 10.0),
        np.zeros(365),
        np.full((365, 24), 2000.0),
        egri=hepsi,
        santral=s,
        bakim=(kapali, tek_unite),
    )
    guc = hepsi.uret(plan, (kapali, tek_unite))
    assert guc[kapali] == pytest.approx(5.886)
    assert guc[~kapali] == pytest.approx(8.829)
    ek = {"akis_m3s": [10] * 12, "can_suyu_orani": 0, "gerceklesme_orani": 1}
    r = masa.bakim(g | ek | {"ortalama_fiyat_tl_mwh": 2000, "bakim_gun": 365 // 26})
    # Göl yok, günlük ortalama fiyat 2000 dolayında: kayıp 2,943 MW x 336 saat x günün fiyatı
    assert np.mean([x["kayip_tl"] for x in r["satirlar"]]) == pytest.approx(
        2.943 * 336 * 2000, rel=0.01
    )


@pytest.mark.parametrize(("tip", "maks"), [("kaplan", 8)])
def test_tasarimda_secilen_boyut_tam_taramayla_ayni(tip, maks, monkeypatch):
    """Her aday kendi çapıyla yeniden çözülünce de aynı boyut birinci çıkar."""
    g = {
        "santral": {
            "net_dusu_m": 60,
            "verim": 0.9,
            "turbin_maks_m3s": 40,
            "makine": {
                "boru_capi_m": 3.5,
                "boru_boyu_m": 1500,
                "turbin_tipi": tip,
                "unite_sayisi": 2,
            },
        },
        "rezervuar": {"min_hm3": 5, "maks_hm3": maks},
        "akis_m3s": [10, 12, 25, 40, 38, 20, 12, 8, 7, 9, 11, 12],
        "ortalama_fiyat_tl_mwh": 2500,
        "kur_tl_usd": 50,
    }
    r = fizibilite.tasarim(g)
    monkeypatch.setattr(fizibilite, "TAM_ADAY", 1000)
    tam = fizibilite.tasarim(g)
    ad = ("debi_m3s", "cap_m", "unite_sayisi")
    assert [r["en_iyi"][k] for k in ad] == [tam["en_iyi"][k] for k in ad]
    assert r["en_iyi"]["npv_tl"] == pytest.approx(tam["en_iyi"]["npv_tl"], rel=1e-6)
    assert sum(n["tam"] for n in r["noktalar"]) == 4 and all(n["tam"] for n in tam["noktalar"])
    # Seçilen boyutun yazılan enerjisi, o boyutla ayrıca yapılan fizibiliteninkidir
    s = g["santral"]
    makine = s["makine"] | {
        "boru_capi_m": r["en_iyi"]["cap_m"],
        "unite_sayisi": r["en_iyi"]["unite_sayisi"],
    }
    secilen = s | {"turbin_maks_m3s": r["en_iyi"]["debi_m3s"], "makine": makine}
    f = fizibilite.fizibilite(g | {"santral": secilen})
    assert f["enerji_mwh"] == pytest.approx(r["en_iyi"]["enerji_mwh"], rel=1e-6)


if __name__ == "__main__":
    metin = BELGE.read_text(encoding="utf-8").splitlines()
    ilk = metin.index("| --- | --- | --- | --- | --- | --- |") + 1
    son = next((i for i in range(ilk, len(metin)) if not metin[i].startswith("| ")), len(metin))
    BELGE.write_text("\n".join(metin[:ilk] + tablo() + metin[son:]) + "\n", encoding="utf-8")
