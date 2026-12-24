"""Türkiye'de HES finansmanı: enflasyon, kur, YEKDEM, sistem ve DSİ bedelleri, kredi ve vergi.

Hesap cari TL ile yapılır, sonuç bugünün TL'siyle verilir. Kaynaklar: docs/kararlar/0013-turkiye-ekonomisi.md
"""

import math
from dataclasses import dataclass, fields, replace
from itertools import pairwise

from hesplan import fizibilite as fz
from hesplan.denetim import SenaryoHatasi, _sayi
from hesplan.ekonomi import Proje, geri_odeme, irr, npv

# 1 Temmuz 2021 - 31 Aralık 2030 arasında işletmeye giren tesisler. Fiyatlar Aralık 2026 dönemi.
YEKDEM = {
    "rezervuar": {"ad": "Rezervuarlı", "tl_mwh": 4035.8, "taban_usd": 67.5, "tavan_usd": 82.5},
    "nehir": {"ad": "Nehir tipi", "tl_mwh": 3783.5, "taban_usd": 63.0, "tavan_usd": 77.0},
}
YEKDEM_YIL, YERLI_YIL, YEKDEM_SON_YIL = 10, 5, 2030
YERLI_TL_MWH = 807.2
YEKDEM_KUR_PAYI = 0.6  # kalan %40 üretici ve tüketici enflasyonu


@dataclass(frozen=True)
class Kosullar:
    kur_tl_usd: float = 51.4
    # TCMB Piyasa Katılımcıları Anketi, Aralık 2026: 12 ay, 24 ay ve 5 yıl sonrası yıllık TÜFE
    enflasyon_1: float = 0.241
    enflasyon_2: float = 0.186
    enflasyon_5: float = 0.123
    enflasyon_uzun: float = 0.08  # 10. yıldan sonra, varsayım
    dolar_enflasyonu: float = 0.025
    reel_kur_degisimi: float = 0.0  # dolar, enflasyon farkından yılda ne kadar çok artar
    reel_ptf_degisimi: float = 0.0
    ilk_yil: int = 2027  # yatırımın başladığı takvim yılı
    yekdem_tipi: str = "rezervuar"
    yerli_aksam_payi: float = 0.0
    iletim_tl_mwh: float = 170.4  # 2026: üretim enerji bedeli 109,68 + sistem işletim 60,71
    iletim_tl_mw_yil: float = 185_000.0
    dsi_havza_tl_mwh: float = 19.44  # 2026
    kaynak_katki_tl_mwh: float = 0.0  # ihale teklifi veya DSİ'nin ilan ettiği bedel
    kredi_orani: float = 0.70
    kredi_dolar: bool = True
    faiz: float = 0.09
    vade_yil: int = 10
    vergi_orani: float = 0.25
    amortisman_yil: int = 25
    yeniden_degerleme: bool = False
    sok: float = 0.0  # işletmenin ilk yılında kurun tek seferlik ek artışı

    def __post_init__(self):
        for f in fields(self):
            if f.type in (float, "float"):
                _sayi(f.name, getattr(self, f.name))
        for ad, alt, ust in (
            ("kur_tl_usd", 0.01, 1e6),
            ("enflasyon_1", -0.5, 5),
            ("enflasyon_2", -0.5, 5),
            ("enflasyon_5", -0.5, 5),
            ("enflasyon_uzun", -0.5, 5),
            ("dolar_enflasyonu", -0.5, 1),
            ("reel_kur_degisimi", -0.5, 1),
            ("reel_ptf_degisimi", -0.5, 1),
            ("yerli_aksam_payi", 0, 1),
            ("iletim_tl_mwh", 0, 1e5),
            ("iletim_tl_mw_yil", 0, 1e8),
            ("dsi_havza_tl_mwh", 0, 1e5),
            ("kaynak_katki_tl_mwh", 0, 1e5),
            ("kredi_orani", 0, 0.95),
            ("faiz", 0, 2),
            ("vade_yil", 1, 40),
            ("vergi_orani", 0, 0.99),
            ("amortisman_yil", 1, 100),
            ("ilk_yil", 2020, 2100),
            ("sok", 0, 5),
        ):
            if not alt <= getattr(self, ad) <= ust:
                raise SenaryoHatasi(f"{ad} {alt} ile {ust} arasında olmalı: {getattr(self, ad)}")
        if self.yekdem_tipi not in YEKDEM:
            raise SenaryoHatasi(f"Bilinmeyen YEKDEM tipi: {self.yekdem_tipi}")

    def enflasyon(self, yil: int) -> float:
        """yil. yıldaki TL enflasyonu; anket noktaları arasında doğrusal."""
        x = (
            (1, self.enflasyon_1),
            (2, self.enflasyon_2),
            (5, self.enflasyon_5),
            (10, self.enflasyon_uzun),
        )
        for (a, p), (b, q) in pairwise(x):
            if yil <= b:
                return p + (q - p) * (max(yil, a) - a) / (b - a)
        return self.enflasyon_uzun


def _endeksler(k: Kosullar, son: int, ilk_isletme: int) -> tuple[list, list, list]:
    """Yıl başına TL fiyat düzeyi, dolar kuru ve dolar fiyat düzeyi; 0. yıl bugündür."""
    tl, kur, usd = [1.0], [k.kur_tl_usd], [1.0]
    for t in range(1, son + 1):
        e = k.enflasyon(t)
        tl.append(tl[-1] * (1 + e))
        artis = (1 + e) / (1 + k.dolar_enflasyonu) * (1 + k.reel_kur_degisimi)
        kur.append(kur[-1] * artis * (1 + k.sok if t == ilk_isletme else 1))
        usd.append(usd[-1] * (1 + k.dolar_enflasyonu))
    return tl, kur, usd


def yekdem_fiyatlari(k: Kosullar, tl: list, kur: list) -> list[float]:
    """Cari TL/MWh. %60 kur, %40 enflasyonla güncellenir; dolar taban ve tavanının dışına çıkmaz."""
    y = YEKDEM[k.yekdem_tipi]
    f, sonuc = y["tl_mwh"], []
    for t in range(len(tl)):
        if t:
            f *= YEKDEM_KUR_PAYI * kur[t] / kur[t - 1] + (1 - YEKDEM_KUR_PAYI) * tl[t] / tl[t - 1]
        f = min(max(f, y["taban_usd"] * kur[t]), y["tavan_usd"] * kur[t])
        sonuc.append(f)
    return sonuc


def nakit(p: Proje, mw: float, k: Kosullar, yekdem: bool) -> dict:
    """Yıl yıl cari TL nakit akışı. p: bugünün fiyatlarıyla fizibilite projesi."""
    insaat = len(p.yatirim_tl)
    son = insaat + p.omur_yil - 1
    tl, kur, _ = _endeksler(k, son, insaat)
    yek = yekdem_fiyatlari(k, tl, kur)
    # Yatırım tutarları o yılın fiyatıyla; dışarıdan alınan pay ayrılmadığı için TL enflasyonuyla artar
    yatirim = [x * tl[t] for t, x in enumerate(p.yatirim_tl)]
    borc = [x * k.kredi_orani / (kur[t] if k.kredi_dolar else 1) for t, x in enumerate(yatirim)]
    bakiye = 0.0
    for x in borc:  # inşaatta faiz ödenmez, borca eklenir; çekilen kredi yıl sonunda bakiyeye girer
        bakiye = bakiye * (1 + k.faiz) + x
    insaat_faizi = bakiye - math.fsum(borc)
    # Aktife giren tutar: yatırım ve inşaat dönemi faizi
    cevrim = kur[insaat - 1] if k.kredi_dolar else 1.0
    maliyet = math.fsum(yatirim) + insaat_faizi * cevrim
    vade = min(k.vade_yil, p.omur_yil)
    taksit = bakiye / vade
    satirlar = [
        {
            "yil": k.ilk_yil + t,
            "gelir": 0.0,
            "isletme": 0.0,
            "bedeller": 0.0,
            "vergi": 0.0,
            "borc_odeme": 0.0,
            "yatirim": x,
            "ozkaynak": -x * (1 - k.kredi_orani),
            "proje": -x,
            "dscr": None,
            "fiyat": None,
        }
        for t, x in enumerate(yatirim)
    ]
    zararlar: list[list[float]] = []
    for n in range(1, p.omur_yil + 1):
        t = insaat + n - 1
        destek = yekdem and n <= YEKDEM_YIL
        fiyat = (
            yek[t] if destek else p.ortalama_fiyat_tl_mwh * tl[t] * (1 + k.reel_ptf_degisimi) ** t
        )
        if destek and n <= YERLI_YIL:
            fiyat += YERLI_TL_MWH * k.yerli_aksam_payi * tl[t]
        gelir = p.yillik_enerji_mwh * fiyat
        isletme = (p.sabit_gider_tl_yil + p.yillik_enerji_mwh * p.degisken_gider_tl_mwh) * tl[t]
        isletme += math.fsum(x for yil, x in p.yenileme_tl if yil == n) * tl[t]
        birim = k.iletim_tl_mwh + k.dsi_havza_tl_mwh + k.kaynak_katki_tl_mwh
        bedel = (p.yillik_enerji_mwh * birim + mw * k.iletim_tl_mw_yil) * tl[t]
        kurlu = kur[t] if k.kredi_dolar else 1.0
        faiz = anapara = kur_farki = 0.0
        if n <= vade:
            faiz, anapara = bakiye * k.faiz * kurlu, taksit * kurlu
            # Dolar borcun TL karşılığının büyümesi vergide giderdir
            kur_farki = bakiye * (kurlu - (kur[t - 1] if k.kredi_dolar else 1.0))
            bakiye -= taksit
        amortisman = maliyet / k.amortisman_yil if n <= k.amortisman_yil else 0.0
        if k.yeniden_degerleme:
            amortisman *= tl[t] / tl[insaat - 1]
        matrah = gelir - isletme - bedel - faiz - kur_farki - amortisman
        if n == p.omur_yil and not k.yeniden_degerleme:
            matrah -= maliyet * max(0, 1 - n / k.amortisman_yil)
        hurda = p.hurda_tl * tl[t] if n == p.omur_yil else 0.0
        matrah += hurda
        zararlar = [z for z in zararlar if n - z[0] <= p.zarar_devir_yil]
        if matrah < 0:
            zararlar.append([n, -matrah])
            matrah = 0.0
        for z in zararlar:
            dusulen = min(matrah, z[1])
            z[1] -= dusulen
            matrah -= dusulen
        vergi = matrah * k.vergi_orani
        serbest = gelir + hurda - isletme - bedel - vergi
        odeme = faiz + anapara
        satirlar.append(
            {
                "yil": k.ilk_yil + t,
                "gelir": gelir + hurda,
                "isletme": isletme,
                "bedeller": bedel,
                "vergi": vergi,
                "borc_odeme": odeme,
                "yatirim": 0.0,
                "ozkaynak": serbest - odeme,
                "proje": serbest,
                "dscr": serbest / odeme if odeme > 0 else None,
                "fiyat": fiyat,
            }
        )
    reel = [s["ozkaynak"] / tl[t] for t, s in enumerate(satirlar)]
    dolar = [s["ozkaynak"] / kur[t] for t, s in enumerate(satirlar)]
    dscr = [s["dscr"] for s in satirlar if s["dscr"] is not None]
    irr_reel, notu = irr(reel)
    return {
        "yillar": satirlar,
        "tl_duzeyi": tl,
        "kur": kur,
        "npv_tl": npv(reel, p.iskonto_orani),
        "irr_reel": irr_reel,
        "irr_dolar": irr(dolar)[0],
        "irr_notu": notu,
        "geri_odeme_yil": geri_odeme(reel),
        "ozkaynak_tl": -math.fsum(min(0.0, x) for x in reel[:insaat]),
        "en_dusuk_dscr": min(dscr) if dscr else None,
        "ortalama_dscr": math.fsum(dscr) / len(dscr) if dscr else None,
        "ek_para_tl": -math.fsum(min(0.0, x) for x in reel[insaat:]),
        "reel": reel,
    }


def incele(p: Proje, mw: float, ayar: dict | None = None) -> dict:
    """PTF ve YEKDEM ile sonuç, dayanıklılık denemeleri ve taşınabilecek kredi oranı."""
    alanlar = {f.name for f in fields(Kosullar)}
    k = Kosullar(**{a: v for a, v in (ayar or {}).items() if a in alanlar and v is not None})
    isletme_yili = k.ilk_yil + len(p.yatirim_tl)
    ptf = nakit(p, mw, k, False)
    yek = nakit(p, mw, k, True) if isletme_yili <= YEKDEM_SON_YIL else None
    iyi = yek is not None and yek["npv_tl"] > ptf["npv_tl"]

    def dene(p2=p, **ek):
        return nakit(p2, mw, replace(k, **ek), iyi)

    denemeler = [
        ("Bu kabullerle", yek if iyi else ptf),
        ("Dolar %30 fazla artarsa", dene(sok=0.3)),
        ("Faiz 3 puan yüksekse", dene(faiz=k.faiz + 0.03)),
        ("Su %25 az gelirse", dene(replace(p, yillik_enerji_mwh=0.75 * p.yillik_enerji_mwh))),
        ("Yatırım %25 artarsa", dene(replace(p, yatirim_tl=tuple(1.25 * x for x in p.yatirim_tl)))),
        ("PTF %25 düşükse", dene(replace(p, ortalama_fiyat_tl_mwh=0.75 * p.ortalama_fiyat_tl_mwh))),
        ("Kredisiz", dene(kredi_orani=0.0)),
    ]
    oranlar = [x / 20 for x in range(20)]
    egri = []
    for x in oranlar:
        r = dene(kredi_orani=x)
        egri.append([x, r["en_dusuk_dscr"], r["irr_reel"], r["npv_tl"]])
    uygun = [x for x, d, *_ in egri if d is None or d >= 1.2]
    return {
        "ptf": ptf,
        "yekdem": yek,
        "yekdem_iyi": iyi,
        "isletme_yili": isletme_yili,
        "denemeler": [[ad, r["npv_tl"], r["irr_reel"], r["en_dusuk_dscr"]] for ad, r in denemeler],
        "kredi_egrisi": egri,
        "en_cok_kredi": max(uygun) if uygun else 0.0,
        "esik_yekdem_tl_mwh": YEKDEM[k.yekdem_tipi]["tl_mwh"],
    }


def santral_finansmani(g: dict) -> dict:
    """Fizibilite girdisinden finansman sonucu. g["finans"]: Kosullar alanları."""
    r = fz.fizibilite(g)
    p = fz.proje(g, r)
    ayar = {**(g.get("finans") or {}), "kur_tl_usd": g["kur_tl_usd"], "vergi_orani": p.vergi_orani}
    return incele(p, r["guc_mw"], ayar) | {
        "yatirim_tl": r["yatirim_tl"],
        "ptf_ortalama_tl_mwh": p.ortalama_fiyat_tl_mwh,
        "iskonto_orani": p.iskonto_orani,
    }
