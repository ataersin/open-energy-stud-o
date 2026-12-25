"""Türbin seçimi: hangi tip nerede çalışır, hangisi yılda ne üretir ve verim tepesi nasıldır.

Aralıklar ve kaynaklar: docs/kararlar/0051-turbin-secimi.md
"""

import math

import numpy as np

from hesplan.denetim import SenaryoHatasi, _sayi
from hesplan.dinamik import tasarim_devri
from hesplan.makine import Makine
from hesplan.su_ozellikleri import en_yuksek_kurulum_m
from hesplan.verim import DUSU_ETKISI, TIPLER, dusulu_verim, goreli_verim

G = 9.81
TIP_SIRASI = ("pelton", "francis", "kaplan", "uskur", "capraz")
NQE = {  # özgül hız (ESHA rehberi, tablo 6.2); Pelton'da tek jet için
    "pelton": (0.005, 0.025),
    "francis": (0.05, 0.33),
    "kaplan": (0.19, 1.55),
    "uskur": (0.19, 1.55),
}
TEPE_VERIM = {  # türbinin en yüksek verimi (ESHA rehberi, tablo 6.7); çapraz akışlı 0005'teki eğriden
    "pelton": 0.90,
    "francis": 0.94,
    "kaplan": 0.93,
    "uskur": 0.91,
    "capraz": 0.79,
}
TEK_JET_VERIMI = 0.89
ELEKTRIK_VERIMI = 0.96  # jeneratör ve trafo birlikte, varsayım
CAP_M = {"pelton": (0.3, 5), "francis": (0.3, 10), "kaplan": (0.3, 11), "uskur": (0.3, 11)}
EN_AZ_DEVIR = 60  # devir/dakika; daha yavaş jeneratör yapılmaz sayılır
EN_COK_JET = 6
CAPRAZ_EN_COK_M3S = 9.8  # çark 1,25 m'ye ulaşınca rehber bağıntısı biter
CAPRAZ_EN_COK_MW = 5
EN_COK_UNITE = 4
YETERLI_PAY = 0.985  # en çok üretenin bu payına ulaşan en az üniteli seçenek önerilir


def aday(tip: str, debi_m3s: float, dusu_m: float, senkron: bool = True) -> dict:
    """Bir ünitenin devri, çapı ve uygunluğu. `neden` boşsa bu tip bu noktada kullanılabilir.
    senkron kapalıysa devir 50 Hz'e yuvarlanmaz; harita sınırları böyle düzgün çıkar."""
    alt, ust = TIPLER[tip][2]
    en_iyi = None
    for jet in range(1, EN_COK_JET + 1) if tip == "pelton" else (1,):
        x = _olc(tip, debi_m3s, dusu_m, jet, senkron)
        if en_iyi is None or (en_iyi["neden"] and not x["neden"]):
            en_iyi = x
        if not x["neden"]:
            break
    if not alt <= dusu_m <= ust:
        en_iyi["neden"] = f"düşü {alt}-{ust} m dışında"
    return en_iyi


def _olc(tip: str, debi: float, dusu: float, jet: int, senkron: bool) -> dict:
    d, q = tasarim_devri(tip, debi, dusu, jet), debi / (jet if tip == "pelton" else 1)
    olcek = math.sqrt(q) / (G * dusu) ** 0.75
    nqe, kutup = d["devir_dk"] / 60 * olcek, d["cift_kutup"]
    if tip in NQE:  # tipik devir sınırın dışına düşerse sınırdaki senkron devir denenir
        a, b = NQE[tip]
        if nqe > b:
            kutup = math.ceil(50 * olcek / b)
        elif nqe < a:
            kutup = max(2, math.floor(50 * olcek / a))
    if not senkron:
        e, k = 1 / olcek, {"francis": 1.924 / dusu**0.512, "pelton": 0.0859 / dusu**0.243}
        hedef = k.get(tip, 2.294 / dusu**0.486)
        if tip in NQE:
            hedef = min(max(hedef, NQE[tip][0]), NQE[tip][1])
        kutup = 50 / min(25, max(1, hedef * e))
    kutup = min(kutup, round(3000 / EN_AZ_DEVIR))
    if kutup != d["cift_kutup"]:
        d = tasarim_devri(tip, debi, dusu, jet, 3000 / kutup)
        nqe = d["devir_dk"] / 60 * olcek
    neden = ""
    if tip == "capraz":
        if debi > CAPRAZ_EN_COK_M3S or 1e-3 * G * debi * dusu * TEPE_VERIM[tip] > CAPRAZ_EN_COK_MW:
            neden = "ünite bu tip için çok büyük"
    else:
        (a, b), (en_az, en_cok) = NQE[tip], CAP_M[tip]
        if d["cap_m"] > en_cok:
            neden = "çark çok büyük"
        elif d["cap_m"] < en_az:
            neden = "çark çok küçük"
        elif not a * (1 - 1e-9) <= nqe <= b * (1 + 1e-9):
            neden = "dönüş hızı bu tipe uymuyor"
    return {
        "tip": tip,
        "jet": jet if tip == "pelton" else None,
        "devir_dk": d["devir_dk"],
        "cap_m": d["cap_m"],
        "nqe": nqe,
        "neden": neden,
    }


def harita(adim: int = 48) -> dict:
    """Her tipin çalışabildiği alan: {tip: [[düşü m, en az m3/s, en çok m3/s], ...]}, ünite başına."""
    debiler, sonuc = np.geomspace(0.02, 1000, 220), {}
    for tip in TIP_SIRASI:
        satirlar = []
        for h in np.geomspace(*TIPLER[tip][2], adim):
            uygun = [q for q in debiler if not aday(tip, float(q), float(h), False)["neden"]]
            if uygun:
                satirlar.append([float(h), float(min(uygun)), float(max(uygun))])
        sonuc[tip] = satirlar
    return sonuc


def yillik(tip, unite: int, debi, dusu, akis: np.ndarray, jet=None, tepe=None) -> dict:
    """Göl yokmuş gibi, akarsuyun debi süreklilik eğrisi boyunca üretim. Su eş üniteler arasında eşit
    bölünür; her debide en çok gücü veren ünite sayısı çalışır."""
    m = Makine(turbin_tipi=tip, unite_sayisi=unite, **({"jet_sayisi": jet} if jet else {}))
    tepe = tepe or (TEK_JET_VERIMI if jet == 1 else TEPE_VERIM[tip])
    bir, guc, gecen = debi / unite, np.zeros(len(akis)), np.zeros(len(akis))
    yukler = np.linspace(m.en_az_debi_orani, 1, 201)
    goreli = np.array([goreli_verim(m, float(x), dusu) for x in yukler])
    for k in range(1, unite + 1):
        yuk = np.minimum(1, akis / (k * bir))
        verim = np.where(yuk >= m.en_az_debi_orani, np.interp(yuk, yukler, goreli), 0)
        mw = 1e-3 * G * k * bir * yuk * dusu * verim * tepe * ELEKTRIK_VERIMI
        gecen = np.where(mw > guc, k * bir * yuk, gecen)
        guc = np.maximum(guc, mw)
    su, enerji = gecen.mean(), guc.mean() * 8760
    return {
        "enerji_mwh": float(enerji),
        "guc_mw": float(1e-3 * G * debi * dusu * goreli[-1] * tepe * ELEKTRIK_VERIMI),
        "ortalama_verim": float(guc.mean() / (1e-3 * G * su * dusu)) if su > 0 else 0.0,
        "kullanilan_su": float(su / akis.mean()) if akis.mean() > 0 else 0.0,
        "en_az_m3s": m.en_az_debi_orani * bir,
    }


def karsilastir(g: dict) -> dict:
    """Santralin düşü ve debisi için bütün tipler ve 1-4 ünite."""
    debi, dusu = g["debi_m3s"], g["dusu_m"]
    for ad, x in (("Türbin debisi", debi), ("Düşü", dusu)):
        _sayi(ad, x)
        if x <= 0:
            raise SenaryoHatasi(f"{ad} pozitif olmalı")
    akis = np.asarray(g["sureklilik_m3s"], float)
    if len(akis) < 12 or not np.isfinite(akis).all() or akis.min() < 0:
        raise SenaryoHatasi("Debi süreklilik eğrisi en az 12 pozitif noktadan oluşmalı")
    akis = np.maximum(0, akis - (g.get("can_suyu_m3s") or 0))
    kot, sicaklik = g.get("kot_m") or 0, g.get("sicaklik_c")
    sicaklik = 15 if sicaklik is None else sicaklik
    satirlar = []
    for tip in TIP_SIRASI:
        for unite in range(1, EN_COK_UNITE + 1):
            a = aday(tip, debi / unite, dusu)
            satir = a | {"unite": unite, "ad": TIPLER[tip][0]}
            satir["kurulum_m"] = en_yuksek_kurulum_m(tip, dusu, sicaklik, kot)
            if not a["neden"]:
                satir |= yillik(tip, unite, debi, dusu, akis, a["jet"])
            satirlar.append(satir)
    uygun = [s for s in satirlar if not s["neden"]]
    oneri = None
    if uygun:
        sinir = YETERLI_PAY * max(s["enerji_mwh"] for s in uygun)
        yeten = [s for s in uygun if s["enerji_mwh"] >= sinir]
        oneri = min(yeten, key=lambda s: (s["unite"], -s["enerji_mwh"]))
    return {
        "satirlar": satirlar,
        "oneri": oneri and {"tip": oneri["tip"], "unite": oneri["unite"], "jet": oneri["jet"]},
        "harita": harita(),
    }


def tepe(g: dict) -> dict:
    """Seçili türbinin verim tepesi: düşü ve ünite debisine göre toplam verim (%)."""
    s, ham = g["santral"], g["santral"].get("makine") or {}
    makine = Makine.sozlukten({k: v for k, v in ham.items() if v is not None})
    tip, tasarim = makine.turbin_tipi, s["net_dusu_m"]
    if makine.uniteler or tip not in DUSU_ETKISI:
        raise SenaryoHatasi(
            "Verim tepesi eş üniteli ve hazır eğrili tiplerde çizilir. Farklı üniteli, sabit verimli "
            "veya kendi eğrisi yazılmış türbinde düşünün etkisini üreticinin tablosu belirler."
        )
    bir = s["turbin_maks_m3s"] / makine.unite_sayisi
    dusuler = tasarim * np.linspace(0.6, 1.3, 36)
    oranlar = np.linspace(makine.en_az_debi_orani, 1, 41)
    verim = [
        [
            100 * s["verim"] * dusulu_verim(makine, float(x), float(h), tasarim)
            if x <= math.sqrt(h / tasarim) + 1e-9  # tam açık kanattan geçebilen debi
            else None
            for x in oranlar
        ]
        for h in dusuler
    ]
    return {
        "dusu_m": dusuler.tolist(),
        "debi_m3s": (bir * oranlar).tolist(),
        "verim": verim,
        "tasarim_m": tasarim,
        "sinir_m": [0.65 * tasarim, 1.25 * tasarim] if tip in ("francis", "kaplan") else None,
    }
