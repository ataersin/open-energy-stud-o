"""Santral dinamiği: hız, güç ve boru basıncının saniyelik değişimi; türbin çarkındaki akış.

Kurallar, kaynaklar ve varsayımlar: docs/kararlar/0018-santral-dinamigi.md
"""

import math

import numpy as np

from hesplan.denetim import SenaryoHatasi, _sayi
from hesplan.fizibilite import _isale_kaybi, _oku, et_kalinligi_m
from hesplan.makine import Makine
from hesplan.su_ozellikleri import en_yuksek_kurulum_m
from hesplan.su_yolu import G, dalga_hizi, kayiplar
from hesplan.uniteler import Unite, uniteleri_denetle
from hesplan.verim import goreli_verim

# tip: ambalman hızı / anma hızı, boşta su payı, debinin hıza bağlılığı (d(q)/d(n))
TURBIN = {
    "francis": (1.8, 0.08, -0.2),
    "kaplan": (2.6, 0.10, 0.3),
    "uskur": (2.3, 0.12, 0.3),
    "pelton": (1.85, 0.03, 0.0),
    "capraz": (1.8, 0.05, 0.0),
}
OLAYLAR = ("yuk_atma", "takili", "yuk_degisimi", "devreye_alma")
EN_COK_ADIM = 60_000
ORTA = math.sqrt(0.5)  # çıkış alanını ikiye bölen yarıçapın dış yarıçapa oranı
SAPTIRICI_S = 1.5  # Pelton saptırıcısının su huzmesini çarktan ayırma süresi


def _secili_unite(g: dict) -> Unite | None:
    """Farklı ünitelerde incelenen ünite: `dinamik.unite` kimliği, yoksa en büyüğü. Eş ünitede None."""
    uniteler = (g["santral"].get("makine") or {}).get("uniteler")
    if not uniteler:
        return None
    uniteler, kimlik = uniteleri_denetle(uniteler), (g.get("dinamik") or {}).get("unite")
    if kimlik is None:
        return max(uniteler, key=lambda u: u.debi_maks_m3s)
    for u in uniteler:
        if u.kimlik == kimlik:
            return u
    raise SenaryoHatasi(f"İncelenecek ünite yok: {kimlik}")


def makine_tipi(g: dict) -> str:
    u = _secili_unite(g)
    tip = u.turbin_tipi if u else (g["santral"].get("makine") or {}).get("turbin_tipi", "francis")
    if tip in TURBIN:
        return tip
    dusu = g["santral"]["net_dusu_m"]  # kendi eğrisi veya sabit verim: düşüye uygun tip
    return "pelton" if dusu > 300 else "francis" if dusu > 35 else "kaplan"


def atalet_suresi(mw: float) -> float:
    """Ünitenin duruştan anma hızına anma torkuyla çıkma süresi (Tm), s. Üretici değeri yoksa."""
    return float(np.interp(math.log10(max(mw, 1e-3)), [-1, 0, 2], [1.5, 2.5, 7.0]))


def _tork(q, h, n, ambalman, bosta):
    """Anma torkuna oran. Tork hızla doğrusal azalır, ambalman hızında sıfırdır."""
    x = (q - bosta) / (1 - bosta)
    if x <= 0:
        return x * n  # su çarkı çevirmeye yetmez, çark suyu ve havayı sürükler
    kok = math.sqrt(max(h, 0.0))
    return x * (ambalman * kok - n) / (ambalman - 1)


def _ayarlar(tw: float, tm: float) -> tuple[float, float]:
    """Regülatörün geçici eğimi ve sıfırlama süresi (Kundur, 1994)."""
    t = min(max(tw, 0.3), 4.0)
    return (2.3 - (t - 1) * 0.15) * t / tm, (5 - (t - 1) * 0.5) * t


def _unite_verimi(u: Unite, oran: float, net: float) -> float:
    """Farklı ünitelerden birinin, jeneratör dahil verimi."""
    if u.performans:
        return float(u.performans.oku(oran * u.debi_maks_m3s, net)) * u.jenerator_verimi
    return u.verim * goreli_verim(u, oran, net) * u.jenerator_verimi


class _Sistem:
    """Bir santralin boru, türbin ve ünite sabitleri. Bütün üniteler birlikte davranır; farklı
    ünitelerde ortak borudaki suyun tamamı, incelenen ünitenin tipi ve ataletiyle hesaplanır."""

    def __init__(self, g: dict):
        o, ek = _oku(g), g.get("dinamik") or {}
        if not o["boy"] or not o["cap"]:
            raise SenaryoHatasi("Boru ekranında boru çapını ve boyunu yazın")
        self.tip = makine_tipi(g)
        ambalman, self.bosta, self.hiz_etkisi = TURBIN[self.tip]
        u = _secili_unite(g)
        self.brut, self.debi, self.cap, self.boy = o["brut"], o["debi"], o["cap"], o["boy"]
        unite = (g["santral"].get("makine") or {}).get("unite_sayisi") or 1
        self.birim = u.debi_maks_m3s if u else self.debi / unite
        bir = self.debi / o["adet"]  # eş borularda hız ve basınç aynıdır, biri incelenir
        kayip = kayiplar(bir, self.cap, self.boy, o["puruz"], o["yerel_k"], o["sicaklik"])
        # Tünelin sonunda denge bacası varsayılır: suyu bu sürede hızlanmaz, yalnız kaybı sayılır
        self.kayip = kayip["surtunme_m"] + kayip["yerel_m"] + _isale_kaybi(o, self.debi)
        if self.kayip >= self.brut / 2:
            raise SenaryoHatasi("Boru kaybı düşünün yarısını geçiyor. Boru çapını büyütün")
        self.net, self.v0 = self.brut - self.kayip, kayip["hiz_m_s"]
        kalinlik = ek.get("kalinlik_mm") or 1000 * et_kalinligi_m(self.cap, self.brut)
        self.mw = 9.81e-3 * self.debi * self.net * g["santral"]["verim"]
        verim = u.verim * u.jenerator_verimi if u else g["santral"]["verim"]
        birim_mw = 9.81e-3 * self.birim * self.net * verim
        self.tw = self.boy * self.v0 / (G * self.net)
        self.tm = ek.get("tm_s") or atalet_suresi(birim_mw)
        self.ambalman = ek.get("ambalman") or ambalman
        # Çok kısa boruda dalga yavaşlatılır: basınç dalgasının yolculuğu zaten önemsizdir
        self.a = min(dalga_hizi(self.cap, kalinlik / 1000), self.boy / 0.01)
        self.kapanma = 6.0 if ek.get("kapanma_s") is None else ek["kapanma_s"]
        self.acilma = 10.0 if ek.get("acilma_s") is None else ek["acilma_s"]
        self.droop = 0.04 if ek.get("droop") is None else ek["droop"]
        for ad, x, alt, ust in (
            ("Atalet süresi", self.tm, 0.2, 60),
            ("Ambalman hızı oranı", self.ambalman, 1.2, 4),
            ("Kapanma süresi", self.kapanma, 0.5, 300),
            ("Açılma süresi", self.acilma, 0.5, 300),
            ("Regülatör eğimi", self.droop, 0.005, 0.2),
        ):
            _sayi(ad, x)
            if not alt <= x <= ust:
                raise SenaryoHatasi(f"{ad} {alt:g} ile {ust:g} arasında olmalı")

    def debi_carpani(self, n):
        return max(0.2, 1 + self.hiz_etkisi * (n - 1))

    def aciklik(self, yuk: float) -> float:
        """Şebekeye bağlıyken verilen yükü (anma gücünün payı) sağlayan açıklık."""
        alt, ust = 0.0, 1.3
        for _ in range(50):
            y = (alt + ust) / 2
            q, h = self.denge(y)
            alt, ust = (y, ust) if _tork(q, h, 1.0, self.ambalman, self.bosta) < yuk else (alt, y)
        return ust

    def denge(self, y: float) -> tuple[float, float]:
        """Durağan akışta debi oranı ve düşü oranı: q = y kök(h), h = brut - kayıp q^2."""
        q = y * math.sqrt(self.brut / self.net / (1 + self.kayip / self.net * y**2))
        return q, (self.brut - self.kayip * q**2) / self.net

    def coz(self, olay: str, sure: float, parca: int, *, yuk=1.0, hedef=None, saptirici=False):
        """Karakteristikler yöntemiyle boru, hız denklemi ve regülatör."""
        parca = max(2, min(parca, math.ceil(self.boy / self.a / 0.005)))
        dt = self.boy / parca / self.a
        while sure / dt > EN_COK_ADIM and parca > 2:
            parca //= 2
            dt = self.boy / parca / self.a
        adim = min(EN_COK_ADIM, math.ceil(sure / dt))
        b, r = self.a / G, self.kayip / self.v0**2 / parca
        basla = olay == "devreye_alma"
        y = 0.0 if basla else self.aciklik(yuk)
        q, h0 = self.denge(y)
        x = np.linspace(0, 1, parca + 1)
        hh, vv = self.brut - self.kayip * q**2 * x, np.full(parca + 1, q * self.v0)
        n, isik, senkron, bagli = (0.0 if basla else 1.0), 1.0, None, 0.0
        rt, tr = _ayarlar(self.tw, self.tm)
        y0, integral, yuk_guc = y, y, yuk
        bosta_aciklik = self.aciklik(0.0)
        kayit = np.empty((adim + 1, 6))
        basinc = np.empty((adim + 1, parca + 1))
        guc = _tork(q, h0, n, self.ambalman, self.bosta) * n
        kayit[0], basinc[0] = (n, y, q, hh[-1], guc, 0.0 if basla else yuk), hh
        for i in range(1, adim + 1):
            t = i * dt
            # Vana (yönlendirici kanat veya iğne)
            if olay == "yuk_atma":
                istek = 0.0
                isik = max(0.0, 1 - t / SAPTIRICI_S) if saptirici else 1.0
            elif olay == "takili":
                istek = y
            else:
                if senkron is not None:  # şebekeye bağlandı: yük rampası
                    istek = min(self.aciklik_hedef, y + dt / self.acilma)
                else:
                    hata = 1 - n - (self.droop * (integral - y0) if not basla else 0.0)
                    ust = min(1.0, bosta_aciklik + 0.12) if basla else 1.0
                    if olay == "yuk_degisimi" and t >= 1:
                        yuk_guc = hedef
                    aday = integral + hata / rt / tr * dt
                    integral = min(ust, max(0.0, aday))
                    istek = min(ust, max(0.0, integral + hata / rt))
            y += min(dt / self.acilma, max(-dt / self.kapanma, istek - y))
            y = max(0.0, y)
            # Boru
            arti = hh[:-1] + b * vv[:-1] - r * vv[:-1] * np.abs(vv[:-1])
            eksi = hh[1:] - b * vv[1:] + r * vv[1:] * np.abs(vv[1:])
            yh, yv = np.empty_like(hh), np.empty_like(vv)
            yh[1:-1], yv[1:-1] = (arti[:-1] + eksi[1:]) / 2, (arti[:-1] - eksi[1:]) / (2 * b)
            yh[0], yv[0] = self.brut, (self.brut - eksi[0]) / b
            c = (y * self.debi_carpani(n) * self.v0) ** 2 / self.net
            yv[-1] = (-b * c + math.sqrt((b * c) ** 2 + 4 * c * max(arti[-1], 0.0))) / 2
            yh[-1] = arti[-1] - b * yv[-1]
            hh, vv = yh, yv
            q, h = vv[-1] / self.v0, hh[-1] / self.net
            # Ünite
            tork = _tork(q * isik, h, n, self.ambalman, self.bosta)
            elektrik = 0.0
            if olay == "yuk_degisimi":
                elektrik = yuk_guc
            if senkron is not None:
                n, elektrik = 1.0, tork
            else:
                n = max(0.0, n + dt * (tork - elektrik / max(n, 0.1)) / self.tm)
                if basla:
                    bagli = bagli + dt if abs(n - 1) < 0.005 else 0.0
                    if bagli >= 2:
                        senkron = t
                        self.aciklik_hedef = self.aciklik(yuk)
            kayit[i], basinc[i] = (n, y, q, hh[-1], tork * n, elektrik), hh
            if senkron is not None and t > senkron + self.acilma + 10:
                break  # devreye alma bitti
        return np.arange(i + 1) * dt, kayit[: i + 1], basinc[: i + 1], senkron


def _ozet(sistem: _Sistem, kayit) -> dict:
    return {
        "en_yuksek_hiz": float(kayit[:, 0].max()),
        "en_dusuk_hiz": float(kayit[:, 0].min()),
        "basinc_artisi": float(kayit[:, 3].max() / sistem.brut - 1),
    }


def _kapanma_tara(sistem: _Sistem, izin_basinc: float, izin_hiz: float, saptirici: bool) -> dict:
    """Kapanma süresi uzadıkça basınç azalır, hız artar. İki sınırı da tutan süre aranır."""
    asil, satirlar = (sistem.kapanma, sistem.tm), []

    def dene(sure, tm=asil[1]):
        sistem.kapanma, sistem.tm = float(sure), tm
        kayit = sistem.coz(
            "yuk_atma", sure + 4 * sistem.boy / sistem.a + 1, 10, saptirici=saptirici
        )[1]
        o = _ozet(sistem, kayit)
        return o["basinc_artisi"], o["en_yuksek_hiz"] - 1

    sureler = np.geomspace(1, 60, 16)
    for sure in sureler:
        satirlar.append([float(sure), *dene(sure)])
    uygun = [s for s, p, n in satirlar if p <= izin_basinc and n <= izin_hiz]
    gereken = None
    basincli = [s for s, p, _ in satirlar if p <= izin_basinc]
    if not uygun and basincli:  # basıncı tutan en kısa sürede hızı tutacak atalet
        alt, ust = asil[1], asil[1] * 16
        if dene(basincli[0], ust)[1] <= izin_hiz:
            for _ in range(9):
                orta = (alt + ust) / 2
                alt, ust = (alt, orta) if dene(basincli[0], orta)[1] <= izin_hiz else (orta, ust)
            gereken = ust
    sistem.kapanma, sistem.tm = asil
    return {
        "tarama": satirlar,
        "uygun": [uygun[0], uygun[-1]] if uygun else None,
        "gereken_tm_s": gereken,
        "en_kisa_basinc_s": basincli[0] if basincli else None,
    }


def dinamik(g: dict) -> dict:
    """Santral dinamiği ekranı. `dinamik`: olay ve ekrandaki ek girdiler."""
    ek = g.get("dinamik") or {}
    s, olay = _Sistem(g), ek.get("olay", "yuk_atma")
    if olay not in OLAYLAR:
        raise SenaryoHatasi(f"Bilinmeyen olay: {olay}")
    yuk, hedef = ek.get("yuk", 1.0), ek.get("hedef", 0.6)
    izin_b, izin_h = ek.get("izin_basinc", 0.3), ek.get("izin_hiz", 0.5)
    for ad, x in (("Yük", yuk), ("Yeni yük", hedef)):
        _sayi(ad, x)
        if not 0.05 <= x <= 1:
            raise SenaryoHatasi(f"{ad} %5 ile %100 arasında olmalı")
    for ad, x in (("İzin verilen basınç artışı", izin_b), ("İzin verilen hız artışı", izin_h)):
        _sayi(ad, x)
        if not 0.05 <= x <= 2:
            raise SenaryoHatasi(f"{ad} %5 ile %200 arasında olmalı")
    saptirici = s.tip == "pelton" and ek.get("saptirici", True) is True
    sure = {
        "yuk_atma": max(20.0, s.kapanma * 1.6),
        "takili": max(20.0, 5 * s.tm),
        "yuk_degisimi": max(60.0, 8 * s.tw + 40),
        "devreye_alma": 300.0,
    }[olay]
    t, kayit, basinc, senkron = s.coz(olay, sure, 20, yuk=yuk, hedef=hedef, saptirici=saptirici)
    sec = np.unique(np.linspace(0, len(t) - 1, min(len(t), 400)).round().astype(int))
    yer = np.unique(np.linspace(0, basinc.shape[1] - 1, 11).round().astype(int))
    devir = tasarim_devri(s.tip, s.birim, s.net, _jet(g), ek.get("devir_dk"))["devir_dk"]
    sonuc = {
        "olay": olay,
        "tip": s.tip,
        "saat_s": t[sec].tolist(),
        **{
            ad: kayit[sec, i].tolist()
            for i, ad in enumerate(("hiz", "aciklik", "debi", "basinc_m", "guc", "elektrik"))
        },
        "boru_m": basinc[np.ix_(sec, yer)].round(2).tolist(),
        "brut_m": s.brut,
        "mw": s.mw,
        "devir_dk": devir,
        "tw_s": s.tw,
        "tm_s": s.tm,
        "tm_varsayim": not ek.get("tm_s"),
        "ambalman": s.ambalman,
        "senkron_s": senkron,
        "saptirici": saptirici,
        **_ozet(s, kayit),
    }
    if olay == "yuk_atma":
        sonuc |= _kapanma_tara(s, izin_b, izin_h, saptirici)
    if olay == "yuk_degisimi":
        sapma = np.abs(kayit[:, 0] - kayit[-1, 0]) > 0.002
        sonuc["durulma_s"] = float(t[np.flatnonzero(sapma)[-1]] - 1) if sapma.any() else 0.0
        sonuc["son_hiz"] = float(kayit[-1, 0])
        ikinci = np.ptp(kayit[len(kayit) * 3 // 4 :, 0])
        sonuc["kararli"] = bool(ikinci < 0.01 and abs(kayit[-1, 0] - 1) < 0.1)
    return sonuc


# ---- Çarkın içi ----
def _jet(g: dict) -> int:
    u = _secili_unite(g)
    if u:
        return int(u.jet_sayisi)
    return int((g["santral"].get("makine") or {}).get("jet_sayisi") or 2)


def tasarim_devri(tip: str, debi: float, net: float, jet: int, devir_dk=None) -> dict:
    """Düşüye uygun özgül hızdan senkron devir (50 Hz) ve çark çapı (ESHA rehberi bağıntıları)."""
    e = G * net
    if tip == "capraz":
        cap = min(1.25, max(0.3, 0.4 * math.sqrt(debi)))
        n = 0.46 * math.sqrt(2 * e) / (math.pi * cap)
    else:
        q = debi / jet if tip == "pelton" else debi
        nqe = {"francis": 1.924 / net**0.512, "pelton": 0.0859 / net**0.243}.get(
            tip, 2.294 / net**0.486
        )
        n = nqe * e**0.75 / math.sqrt(q)
    if devir_dk is not None:
        _sayi("Devir", devir_dk)
        if not 30 <= devir_dk <= 3000:
            raise SenaryoHatasi("Devir 30 ile 3000 devir/dakika arasında olmalı")
        rpm, kutup = float(devir_dk), None
    else:
        kutup = max(2, round(50 / n))  # çift kutup sayısı; 1500 devir/dakika üstü seçilmez
        rpm = 3000 / kutup
    n = rpm / 60
    sonuc = {"devir_dk": rpm, "cift_kutup": kutup}
    if tip == "pelton":
        d = 0.68 * math.sqrt(net) / n
        sonuc["huzme_m"] = math.sqrt(4 * debi / jet / (math.pi * 0.97 * math.sqrt(2 * e)))
    elif tip == "capraz":
        d = 0.46 * math.sqrt(2 * e) / (math.pi * n)
    else:
        nqe = n * math.sqrt(debi) / e**0.75
        k = 0.31 + 2.488 * nqe if tip == "francis" else 0.79 + 1.602 * nqe
        d = 84.5 * k * math.sqrt(net) / rpm
        sonuc["nqe"] = nqe
        if tip == "francis":
            sonuc["giris_capi_m"] = max(0.6, min(3.0, 0.4 + 0.095 / nqe)) * d
    return sonuc | {"cap_m": d}


def _bolge(tip: str, oran: float) -> str:
    """Emme borusundaki akış. oran: debinin en iyi noktadaki debiye oranı."""
    if tip not in ("francis", "uskur"):
        return "duzgun"
    if oran < 0.4:
        return "girdap"
    if oran < 0.7:
        return "halat"
    if oran < 0.85:
        return "ust_halat"
    return "duzgun" if oran <= 1.1 else "ters"


def turbin_ici(g: dict) -> dict:
    """Her yük için çarktaki hızlar, emme borusundaki akış, kavitasyon ve titreşim uyarıları."""
    o, ek, tip = _oku(g), g.get("dinamik") or {}, makine_tipi(g)
    u = _secili_unite(g)
    ham = g["santral"].get("makine") or {}
    makine = Makine.sozlukten({k: v for k, v in ham.items() if v is not None} or {})
    kayip = makine.boru_kaybi(o["debi"], o["debi"])
    net = o["brut"] - kayip
    debi = u.debi_maks_m3s if u else o["debi"] / makine.unite_sayisi
    if net <= 0:
        raise SenaryoHatasi("Boru kaybı düşüden büyük. Boru çapını büyütün")
    e, d = G * net, tasarim_devri(tip, debi, net, _jet(g), ek.get("devir_dk"))
    n = d["devir_dk"] / 60
    oranlar = [k / 20 for k in range(2, 21)]
    if u:
        asinma = [1 - makine.asinma_kaybi_orani * (1 + (1 - x) / 0.75) for x in oranlar]
        verimler = [_unite_verimi(u, x, net) * a for x, a in zip(oranlar, asinma, strict=True)]
    else:
        verimler = [makine.goreli_verim(x, net) * g["santral"]["verim"] for x in oranlar]
    en_iyi = oranlar[int(np.argmax(verimler))]
    satirlar = []
    for x, verim in zip(oranlar, verimler, strict=True):
        q = debi * x
        satir = {"yuk": x, "verim": verim, "mw": 9.81e-3 * q * net * verim}
        if tip == "pelton":
            c = 0.97 * math.sqrt(2 * e)
            u = math.pi * d["cap_m"] * n
            satir |= {"c1": c, "u1": u, "w1": c - u, "huzme_m": d["huzme_m"] * math.sqrt(x)}
        elif tip == "capraz":
            c, u = 0.97 * math.sqrt(2 * e), math.pi * d["cap_m"] * n
            satir |= {"c1": c, "u1": u, "w1": c - u}
        else:
            d1 = d.get("giris_capi_m", d["cap_m"])
            u1, u2 = math.pi * d1 * n, math.pi * d["cap_m"] * n
            alan = math.pi * d["cap_m"] ** 2 / 4 * (1 if tip == "francis" else 1 - 0.4**2)
            cm = q / alan
            # Çıkış kanat açısı sabit: en iyi debide su dönmeden çıkar, az debide çarkla döner
            cu2 = 0.0 if tip == "kaplan" else u2 * (1 - x / en_iyi)
            # Euler türbin denklemi, çıkışta alanı ikiye bölen yarıçapla
            cu1 = (e * min(0.96, verim / 0.96) + ORTA * u2 * ORTA * cu2) / u1
            satir |= {
                "u1": u1,
                "u2": u2,
                "cm": cm,
                "cu1": cu1,
                "cu2": ORTA * cu2,
                "c1": math.hypot(cm, cu1),
                "w1": math.hypot(cm, u1 - cu1),
                "alfa1": math.degrees(math.atan2(cm, cu1)),
                "beta1": math.degrees(math.atan2(cm, u1 - cu1)),
            }
        satirlar.append(satir | {"bolge": _bolge(tip, x / en_iyi)})
    baraj = g.get("baraj") or {}
    kot = float(ek.get("kot_m") or baraj.get("dere_kotu_m") or 0)
    kurulum = en_yuksek_kurulum_m(tip, net, o["sicaklik"], kot)
    boru = None
    if o["boy"] and o["cap"]:
        a = dalga_hizi(o["cap"], et_kalinligi_m(o["cap"], o["brut"]))
        boru = a / (4 * o["boy"])  # göl ucu açık, türbin ucu kapalı borunun ilk titreşimi
    halat = [0.2 * n, 0.4 * n] if tip in ("francis", "uskur") else None
    return {
        "tip": tip,
        **d,
        "net_m": net,
        "debi_m3s": debi,
        "en_iyi_yuk": en_iyi,
        "satirlar": satirlar,
        "kurulum_m": kurulum,
        "kot_m": kot,
        "halat_hz": halat,
        "boru_hz": boru,
        "rezonans": bool(
            halat and boru and any(halat[0] * 0.9 <= k * boru <= halat[1] * 1.1 for k in (1, 3, 5))
        ),
        "ambalman": TURBIN[tip][0],
    }
