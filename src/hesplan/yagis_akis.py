"""Ölçüme göre ayarlanan günlük yağış-akış modeli: GR4J ve derece-gün kar deposu.

Ayar, doğrulama ve sınama dönemleri tarih sırasıyla ayrılır; sınama dönemi ayarda ve model seçiminde
kullanılmaz. Kurallar ve kaynaklar: docs/kararlar/0035-yagis-akis-modeli.md
"""

import math
import re
from datetime import date, timedelta

import numpy as np
from scipy.optimize import differential_evolution

from hesplan import isletme
from hesplan.denetim import SenaryoHatasi, _sayi
from hesplan.fiyat import _TARIH, _sayi_oku

ISINMA = 365  # gün; depoların başlangıç değeri unutulsun diye ölçülere girmez
EN_AZ_GUN = ISINMA + 3 * 365
EN_COK_GUN = 60 * 366
EN_COK_BOSLUK = 0.05  # yağış ve sıcaklıkta doldurulabilecek gün payı
PAYLAR = (0.6, 0.2)  # ayar ve doğrulama; kalanı sınama
# Ad, birim, alt, üst sınır. Sınırlar Perrin (2003) %80 aralığından geniş tutulmuştur
PARAMETRELER = (
    ("Zemin deposu (x1)", "mm", 10.0, 2500.0),
    ("Yeraltı su alışverişi (x2)", "mm/gün", -10.0, 5.0),
    ("Akış deposu (x3)", "mm", 5.0, 500.0),
    ("Suyun toplanma süresi (x4)", "gün", 0.5, 10.0),
    ("Kar erimesi", "mm/°C/gün", 0.5, 10.0),
)
KAR_SINIRI = (-1.0, 3.0)  # °C; altında hepsi kar, üstünde hepsi yağmur, arası doğrusal
_SUTUN = {
    "yagis_mm": r"yağış|yagis|precip|rain|prcp",
    "sicaklik": r"sıcaklık|sicaklik|temp|t2m",
    "debi_m3s": r"debi|akım|akim|akış|akis|flow|discharge",
}
_ADLAR = {"yagis_mm": "Yağış", "sicaklik": "Sıcaklık", "debi_m3s": "Debi"}
_BIRIM = {
    "yagis_mm": {"mm", "mm/gün", "mm/gun", "mm/day", "mm/d", "mm/24h", "kg/m2"},
    "sicaklik": {"°c", "c", "ºc", "celsius"},
    "debi_m3s": {"m3/s", "m3/sn", "m3/sec", "m3s", "cms"},
}
# Birime benzeyen her sözcük; izinli değilse sütun reddedilir
_BIRIM_GIBI = (
    r".*/.*|[°º].*|mm.*|cm|inch|inches|m3.*|hm3.*|dm3.*|m|metre|meter|l|lt|litre|ft3?|cfs|cms|mcm|h|saat.*|hour.*|"
    r"kelvin|fahrenheit|celsius"
)


# ---- Veri ----
def _birim_yazili(baslik: str, ad: str) -> bool:
    """Başlıkta doğru birim yazılı mı? Hiç birim yoksa False; başka bir birim yazılıysa hata."""
    b = baslik.replace("İ", "i").lower().replace("³", "3").replace("²", "2").replace("^", "")
    b = re.sub(r"[\s·.]*\b([a-zçğıöşü]+)\s*(?:-1\b|⁻¹)", r"/\1", b)  # m3 s-1 -> m3/s
    b = re.sub(r"\s*/\s*", "/", re.sub(r"\bm3[_ ]s\b", "m3/s", b.replace("_", " ")))
    sozcukler = [x.strip(".:") for x in re.split(r"[\s()\[\]{},;]+", b) if x]
    desen = _BIRIM_GIBI + ("|[cfk]" if ad == "sicaklik" else "")
    birimler = [x for x in sozcukler if re.fullmatch(desen, x)]
    uygun = [x in _BIRIM[ad] for x in birimler]
    # Ayraç içi birim yeridir: izinli birim içermeyen "(m)" veya "[kg]" birimsiz sayılmaz
    ayraclar = [re.split(r"[\s,;]+", x) for x in re.findall(r"[(\[{]([^)\]}]*)", b)]
    taninmayan = any(not _BIRIM[ad] & {x.strip(".:") for x in a} for a in ayraclar)
    if taninmayan or not all(uygun) or (not uygun and "in" in sozcukler):
        raise SenaryoHatasi(
            f"Birim uygun değil: {baslik!r}. Yağış mm/gün, sıcaklık °C, debi m³/s olmalı"
        )
    return bool(uygun)


def tablo_oku(metin: str) -> dict:
    """Tarih, yağış (mm), sıcaklık (°C) ve debi (m3/s) sütunları olan günlük tablo."""
    satirlar = [x for x in metin.lstrip("\ufeff").splitlines() if x.strip()]
    bas = next(
        (i for i, x in enumerate(satirlar[:30]) if re.search(r"tarih|date", x, re.IGNORECASE)), None
    )
    if bas is None:
        raise SenaryoHatasi("Tabloda 'Tarih' başlığı olan bir satır gerekli")
    ayrac = next((a for a in "\t;," if a in satirlar[bas]), None)
    if ayrac is None:
        raise SenaryoHatasi("Sütunlar noktalı virgül veya sekmeyle ayrılmalı")
    # Büyük I hem Türkçe hem İngilizce küçültülür: SICAKLIK ve PRECIP ikisi de tanınsın
    basliklar = [
        f"{b.replace('İ', 'i').replace('I', 'ı').lower()} {b.replace('İ', 'i').lower()}"
        for b in (x.strip(" \"'") for x in satirlar[bas].split(ayrac))
    ]
    sutun, birimsiz = {}, []
    for ad, desen in _SUTUN.items():
        uyan = [i for i, b in enumerate(basliklar) if re.search(desen, b)]
        if len(uyan) != 1:
            raise SenaryoHatasi(
                f"{_ADLAR[ad]} için {'sütun bulunamadı' if not uyan else 'birden çok sütun var'}"
            )
        if not _birim_yazili(satirlar[bas].split(ayrac)[uyan[0]].strip(" \"'"), ad):
            birimsiz.append(_ADLAR[ad])
        sutun[ad] = uyan[0]
    tarih_sutunu = next(i for i, b in enumerate(basliklar) if re.search(r"tarih|date", b))
    gunler: dict[date, dict] = {}
    for no, satir in enumerate(satirlar[bas + 1 :], bas + 2):
        hucreler = [x.strip(" \"'") for x in satir.split(ayrac)]
        t = _TARIH.search(hucreler[tarih_sutunu]) if tarih_sutunu < len(hucreler) else None
        if not t:
            raise SenaryoHatasi(f"{no}. satırda tarih okunamadı: {satir.strip()[:60]!r}")
        g, a, y, y2, a2, g2 = t.groups()
        try:
            gun = date(int(y or y2), int(a or a2), int(g or g2))
        except ValueError:
            raise SenaryoHatasi(f"{no}. satırdaki tarih geçersiz") from None
        if gun in gunler:
            raise SenaryoHatasi(f"{gun:%d.%m.%Y} iki kez geçiyor; tablo günlük olmalı")
        gunler[gun] = {
            ad: None
            if i >= len(hucreler) or hucreler[i].lower() in ("", "-", "nan", "null", "na", "yok")
            else _sayi_oku(hucreler[i], no)
            for ad, i in sutun.items()
        }
    if not gunler:
        raise SenaryoHatasi("Tabloda gün yok")
    ilk, son = min(gunler), max(gunler)
    adet = (son - ilk).days + 1
    if adet > EN_COK_GUN:
        raise SenaryoHatasi("Tablo en çok 60 yıl olabilir")
    bos = dict.fromkeys(_SUTUN)
    dizi = [gunler.get(ilk + timedelta(days=i), bos) for i in range(adet)]
    return {"ilk_gun": ilk.isoformat(), "birimsiz": birimsiz} | {
        ad: [x[ad] for x in dizi] for ad in _SUTUN
    }


def _doldur(d: np.ndarray) -> None:
    """Boş günler yalnız kendi döneminin günlerinden doldurulur: sonraki dönemin havası öncekine sızmaz."""
    donem = _donemler(len(d))
    for parca in (slice(0, donem["ayar"].stop), donem["dogrulama"], donem["sinama"]):
        x = d[parca]  # görünüm: d değişir
        bos = np.isnan(x)
        if bos.any():
            x[bos] = np.interp(np.flatnonzero(bos), np.flatnonzero(~bos), x[~bos])


def _hazirla(v: dict) -> tuple[date, np.ndarray, np.ndarray, np.ndarray, list[str]]:
    """Denetlenmiş diziler. Eksik debi NaN kalır ve hiçbir ölçüye girmez."""
    ilk = date.fromisoformat(v["ilk_gun"])
    n = len(v["yagis_mm"])
    if n < EN_AZ_GUN:
        raise SenaryoHatasi(
            f"En az {EN_AZ_GUN // 365} yıllık günlük veri gerekli; tabloda {n} gün var"
        )
    if n > EN_COK_GUN or len(v["sicaklik"]) != n or len(v["debi_m3s"]) != n:
        raise SenaryoHatasi("Yağış, sıcaklık ve debi aynı uzunlukta olmalı")
    diziler, uyari = [], []
    for ad, k, alt, ust in (
        ("Yağış", "yagis_mm", 0, 600),
        ("Sıcaklık", "sicaklik", -60, 55),
        ("Debi", "debi_m3s", 0, 1e6),
    ):
        for x in v[k]:
            if x is not None:
                _sayi(ad, x)
                if not alt <= x <= ust:
                    raise SenaryoHatasi(f"{ad} {alt} ile {ust:g} arasında olmalı: {x:g}")
        d = np.array([math.nan if x is None else x for x in v[k]], float)
        bos = np.isnan(d)
        if k != "debi_m3s" and bos.any():
            if bos.mean() > EN_COK_BOSLUK:
                raise SenaryoHatasi(
                    f"{ad} serisinin %{100 * bos.mean():.0f}'i boş; en çok %{100 * EN_COK_BOSLUK:.0f} olabilir"
                )
            if ad == "Yağış":
                d[bos] = 0
            else:
                _doldur(d)
            nasil = (
                "yağışsız sayıldı" if ad == "Yağış" else "aynı dönemin komşu günlerinden dolduruldu"
            )
            uyari.append(f"{ad}: {int(bos.sum())} boş gün {nasil}.")
        elif k == "debi_m3s" and bos.any():
            uyari.append(f"Debi: {int(bos.sum())} boş gün ayara ve ölçülere girmedi.")
        diziler.append(d)
    return ilk, *diziler, uyari


# ---- Model ----
def olasi_buharlasma_mm(sicaklik: np.ndarray, ilk: date, enlem: float) -> np.ndarray:
    """Oudin (2005): PE = Re / (λρ) · (T + 5) / 100, mm/gün. Re: atmosfer dışı ışınım (FAO-56)."""
    gun = np.array(
        [(ilk + timedelta(days=i)).timetuple().tm_yday for i in range(len(sicaklik))], float
    )
    fi = math.radians(enlem)
    uzaklik = 1 + 0.033 * np.cos(2 * np.pi * gun / 365)
    egim = 0.409 * np.sin(2 * np.pi * gun / 365 - 1.39)
    aci = np.arccos(np.clip(-math.tan(fi) * np.tan(egim), -1, 1))
    re = (  # MJ/m2/gün
        24
        * 60
        / np.pi
        * 0.0820
        * uzaklik
        * (aci * math.sin(fi) * np.sin(egim) + math.cos(fi) * np.cos(egim) * np.sin(aci))
    )
    return np.maximum(0, re / 2.45 * (sicaklik + 5) / 100)


def _birim_hidrograf(x4: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """UH1 ve UH2'nin günlük payları; satır gün, sütun parametre takımı."""
    en_cok = math.ceil(float(x4.max()))
    t = np.arange(en_cok + 1)[:, None] / x4
    s1 = np.where(t < 1, t**2.5, 1.0)
    t = np.arange(2 * en_cok + 1)[:, None] / x4
    s2 = np.where(
        t <= 1,
        0.5 * np.minimum(t, 1) ** 2.5,
        np.where(t < 2, 1 - 0.5 * np.maximum(0, 2 - t) ** 2.5, 1),
    )
    return np.diff(s1, axis=0), np.diff(s2, axis=0)


def calistir(p: np.ndarray, yagis: np.ndarray, pe: np.ndarray, sicaklik: np.ndarray) -> dict:
    """Günlük akış (mm). p: (5, takım) parametre; kar erimesi NaN ise bütün yağış yağmurdur.

    Çıktılar (gün, takım). Denge: yağış − buharlaşma + alışveriş − akış = depolardaki artış."""
    p = np.atleast_2d(np.asarray(p, float).T).T
    x1, x2, x3, x4, ddf = p
    m, n = p.shape[1], len(yagis)
    uh1, uh2 = _birim_hidrograf(x4)
    kuyruk1, kuyruk2 = np.zeros((len(uh1) + 1, m)), np.zeros((len(uh2) + 1, m))
    zemin, yol, kar = 0.3 * x1, 0.5 * x3, np.zeros(m)
    kar_var = ~np.isnan(ddf)
    ddf = np.where(kar_var, ddf, 0.0)
    kar_payi = np.clip((KAR_SINIRI[1] - sicaklik) / (KAR_SINIRI[1] - KAR_SINIRI[0]), 0, 1)
    akis, buhar, alisveris = (np.empty((n, m)) for _ in range(3))
    ilk_depo = zemin + yol
    for i in range(n):
        dusen_kar = np.where(kar_var, yagis[i] * kar_payi[i], 0.0)
        kar = kar + dusen_kar
        erime = np.minimum(kar, ddf * max(0.0, sicaklik[i]))
        kar = kar - erime
        su = yagis[i] - dusen_kar + erime
        ara = np.minimum(su, pe[i])  # yağıştan doğrudan buharlaşan
        pn, en = su - ara, pe[i] - ara
        oran = zemin / x1
        th = np.tanh(np.minimum(pn / x1, 13))
        ps = x1 * (1 - oran**2) * th / (1 + oran * th)
        th = np.tanh(np.minimum(en / x1, 13))
        es = zemin * (2 - oran) * th / (1 + (1 - oran) * th)
        zemin = zemin - es + ps
        sizma = zemin * (1 - (1 + (4 / 9 * zemin / x1) ** 4) ** -0.25)
        zemin = zemin - sizma
        pr = sizma + pn - ps
        kuyruk1[:-1] = kuyruk1[1:] + 0.9 * pr * uh1
        kuyruk2[:-1] = kuyruk2[1:] + 0.1 * pr * uh2
        f = x2 * (yol / x3) ** 3.5
        dolu = np.maximum(0, yol + kuyruk1[0] + f)
        dogrudan = np.maximum(0, kuyruk2[0] + f)
        alisveris[i] = (dolu - yol - kuyruk1[0]) + (dogrudan - kuyruk2[0])
        cikan = dolu * (1 - (1 + (dolu / x3) ** 4) ** -0.25)
        yol = dolu - cikan
        akis[i], buhar[i] = cikan + dogrudan, ara + es
    yolda = kuyruk1[1:].sum(axis=0) + kuyruk2[1:].sum(axis=0)
    return {
        "akis_mm": akis,
        "buharlasma_mm": buhar,
        "alisveris_mm": alisveris,
        "depo_artisi_mm": zemin + yol + kar + yolda - ilk_depo,
    }


# ---- Ölçüler ----
def _kge(o: np.ndarray, s: np.ndarray) -> np.ndarray:
    """Kling-Gupta (2009); s: (gün, takım)."""
    so, ss = o.std(), s.std(axis=0)
    r = ((o - o.mean())[:, None] * (s - s.mean(axis=0))).mean(axis=0) / np.maximum(so * ss, 1e-12)
    return 1 - np.sqrt((r - 1) ** 2 + (ss / so - 1) ** 2 + (s.mean(axis=0) / o.mean() - 1) ** 2)


def olculer(gozlem: np.ndarray, tahmin: np.ndarray) -> dict:
    """Eksik gözlemli günler dışında NSE, KGE, RMSE (m3/s) ve sapmalar (oran; artı: tahmin yüksek)."""
    dolu = ~np.isnan(gozlem)
    o, s = gozlem[dolu], tahmin[dolu]
    if len(o) < 90 or o.std() == 0:
        raise SenaryoHatasi("Dönemlerin birinde en az 90 günlük, değişen debi ölçümü gerekli")
    so, ss = np.sort(o), np.sort(s)
    bol, az = max(1, round(0.1 * len(o))), max(1, round(0.3 * len(o)))
    dusuk = float(so[:az].sum())
    return {
        "gun": len(o),
        "nse": float(1 - ((o - s) ** 2).sum() / ((o - o.mean()) ** 2).sum()),
        "kge": float(_kge(o, s[:, None])[0]),
        "rmse_m3s": float(np.sqrt(((o - s) ** 2).mean())),
        "sapma": float(s.mean() / o.mean() - 1),
        # Süreklilik eğrisinin en yüksek %10 ve en düşük %30'luk ucu
        "sapma_yuksek": float(ss[-bol:].sum() / so[-bol:].sum() - 1),
        "sapma_dusuk": float(ss[:az].sum() / dusuk - 1) if dusuk > 0 else None,
    }


def _amac(o: np.ndarray, s: np.ndarray) -> np.ndarray:
    """Debinin ve karekökünün KGE ortalaması: kök, düşük debileri de hesaba katar."""
    return (_kge(o, s) + _kge(np.sqrt(o), np.sqrt(np.maximum(s, 0)))) / 2


# ---- Ayar ----
def _donemler(n: int) -> dict[str, slice]:
    a = ISINMA + round((n - ISINMA) * PAYLAR[0])
    b = ISINMA + round((n - ISINMA) * (PAYLAR[0] + PAYLAR[1]))
    return {"ayar": slice(ISINMA, a), "dogrulama": slice(a, b), "sinama": slice(b, n)}


def _ayarla(yagis, pe, sicaklik, gozlem_mm, kar: bool, tohum: int) -> np.ndarray:
    """Yalnız ayar döneminin sonuna kadarki veriyi alır; sonrası buraya hiç verilmez."""
    dolu = np.flatnonzero(~np.isnan(gozlem_mm[ISINMA:])) + ISINMA
    o = gozlem_mm[dolu]

    def hedef(p):
        p = p if p.ndim == 2 else p[:, None]
        tam = p if kar else np.vstack([p, np.full(p.shape[1], np.nan)])
        return 1 - _amac(o, calistir(tam, yagis, pe, sicaklik)["akis_mm"][dolu])

    r = differential_evolution(
        hedef,
        [(a, u) for *_, a, u in PARAMETRELER[: 5 if kar else 4]],
        popsize=10,
        maxiter=60,
        tol=1e-3,
        rng=np.random.default_rng(tohum),
        polish=False,
        vectorized=True,
        updating="deferred",
    )
    return r.x if kar else np.r_[r.x, np.nan]


def _mevcut_yontem(ilk, yagis, sicaklik, gozlem, bitis) -> np.ndarray | None:
    """Uygulamanın ayarsız akış tahmini (0009), ayar döneminin aylık ortalamalarıyla."""
    gunler = [ilk + timedelta(days=i) for i in range(len(yagis))]
    ay = np.array([g.month for g in gunler[:bitis]])
    q = [gozlem[:bitis][ay == a] for a in range(1, 13)]
    if any(np.isnan(x).all() for x in q):
        return None
    hava = {"tarih": [g.isoformat() for g in gunler], "yagis_mm": yagis.tolist()}
    normal = [float(yagis[:bitis][ay == a].mean() * isletme.AY_GUN[a - 1]) for a in range(1, 13)]
    if not sum(normal) > 0:
        return None
    return np.array(
        isletme.gelen_su(
            [float(np.nanmean(x)) for x in q],
            gunler,
            normal,
            hava | {"sicaklik": sicaklik.tolist()},
        )
    )


def _mevsim_normali(ilk, gozlem, bitis) -> np.ndarray:
    """Yılın gününe göre 31 günlük pencerede ayar dönemi ortalaması."""
    gun = np.array(
        [min(365, (ilk + timedelta(days=i)).timetuple().tm_yday) for i in range(len(gozlem))]
    )
    o, g = gozlem[:bitis], gun[:bitis]
    genel = float(np.nanmean(o))
    normal = np.full(366, genel)
    for d in range(1, 366):
        uzaklik = np.abs(g - d)
        x = o[np.minimum(uzaklik, 365 - uzaklik) <= 15]
        if not np.isnan(x).all():
            normal[d] = np.nanmean(x)
    return normal[gun]


def _bant(tahmin, gozlem, dogrulama: slice) -> tuple[np.ndarray, np.ndarray]:
    """Doğrulama dönemindeki hatanın %10 ve %90'ından alt ve üst sınır, m3/s; üç debi sınıfında ayrı.

    En düşük sınıfta hata farktır (gözlem - tahmin): tahmin sıfırken oran bir şey anlatmaz. Öbür
    sınıflarda orandır; onların alt sınırı da sıfıra yakınsa (ortalamanın %1'i) yine fark kullanılır."""
    t, o = tahmin[dogrulama], gozlem[dogrulama]
    dolu = ~np.isnan(o)
    t, o = t[dolu], o[dolu]
    sinir = np.quantile(t, [1 / 3, 2 / 3])
    sinif, hepsi = np.searchsorted(sinir, t), np.searchsorted(sinir, tahmin)
    kucuk = sinir[0] < 0.01 * o.mean()
    az, cok = np.zeros(len(tahmin)), np.zeros(len(tahmin))
    for k in range(3):
        icinde, hedef = sinif == k, hepsi == k
        if not icinde.any():  # tahminlerin çoğu eşitse sınıf boş kalabilir
            icinde = np.ones(len(t), bool)
        if k == 0 or kucuk or not (sinif == k).any():
            a, b = np.quantile(o[icinde] - t[icinde], [0.1, 0.9])
            az[hedef], cok[hedef] = tahmin[hedef] + a, tahmin[hedef] + b
        else:
            a, b = np.quantile(o[icinde] / t[icinde], [0.1, 0.9])
            az[hedef], cok[hedef] = tahmin[hedef] * a, tahmin[hedef] * b
    return np.maximum(0, az), np.maximum(0, cok)


def ayarla(g: dict) -> dict:
    """g: tablo_oku çıktısı ve alan_km2, enlem, tohum."""
    ilk, yagis, sicaklik, gozlem, uyarilar = _hazirla(g)
    alan, enlem = g["alan_km2"], g["enlem"]
    for ad, x, a, b in (("Yağış alanı", alan, 0.01, 1e6), ("Enlem", enlem, -66, 66)):
        _sayi(ad, x)
        if not a <= x <= b:
            raise SenaryoHatasi(f"{ad} {a:g} ile {b:g} arasında olmalı")
    tohum = g.get("tohum", 1)
    if type(tohum) is not int or not 0 <= tohum < 2**32:
        raise SenaryoHatasi("Tohum sıfır veya pozitif tam sayı olmalı")
    m3s = alan * 1e3 / 86400  # 1 mm/gün kaç m3/s
    pe, n = olasi_buharlasma_mm(sicaklik, ilk, enlem), len(yagis)
    donem = _donemler(n)
    for ad, d in (("Ayar", "ayar"), ("Doğrulama", "dogrulama"), ("Sınama", "sinama")):
        o = gozlem[donem[d]]
        if (~np.isnan(o)).sum() < 90 or np.nanstd(o) == 0:
            raise SenaryoHatasi(f"{ad} döneminde en az 90 günlük, değişen debi ölçümü gerekli")
    son = donem["ayar"].stop
    dolu = ~np.isnan(gozlem)
    akis_orani = float(np.nansum(gozlem / m3s) / max(yagis[dolu].sum(), 1e-9))
    if not 0.02 <= akis_orani <= 1:
        uyarilar.append(
            f"Ölçülen akış, yağışın %{100 * akis_orani:.0f}'i. Yağış alanı, debi birimi veya "
            "yağış istasyonu yanlış olabilir."
        )

    if birimsiz := g.get("birimsiz"):
        uyarilar.append(
            f"Birimi yazılmamış sütun: {', '.join(birimsiz)}. Yağış mm/gün, sıcaklık °C, debi m³/s sayıldı."
        )

    adaylar = []
    for kar in (False, True):
        if kar and not (sicaklik[:son] < KAR_SINIRI[1]).any():
            continue
        p = _ayarla(yagis[:son], pe[:son], sicaklik[:son], gozlem[:son] / m3s, kar, tohum)
        r = calistir(p[:, None], yagis, pe, sicaklik)
        q = r["akis_mm"][:, 0] * m3s
        d = donem["dogrulama"]
        sec = dolu[d]
        puan = float(_amac(gozlem[d][sec], q[d][sec][:, None])[0])
        adaylar.append((puan, kar, p, r, q))
    puan, kar, p, r, q = max(adaylar, key=lambda x: x[0])

    kiyas = {"model": q, "normal": _mevsim_normali(ilk, gozlem, son)}
    if (eski := _mevcut_yontem(ilk, yagis, sicaklik, gozlem, son)) is not None:
        kiyas["mevcut"] = eski
    olcu = {ad: {d: olculer(gozlem[s], x[s]) for d, s in donem.items()} for ad, x in kiyas.items()}
    az, cok = _bant(q, gozlem, donem["dogrulama"])
    s = donem["sinama"]
    ic = (gozlem[s] >= az[s]) & (gozlem[s] <= cok[s])
    son_olcu = {ad: x["sinama"]["kge"] for ad, x in olcu.items()}
    en_iyi_basit = max(v for ad, v in son_olcu.items() if ad != "model")
    karar = (
        "kullanma"
        if son_olcu["model"] <= en_iyi_basit
        else "iyi"
        if son_olcu["model"] >= 0.6 and abs(olcu["model"]["sinama"]["sapma"]) <= 0.15
        else "zayif"
    )
    sinirda = [
        ad
        for (ad, _, a, u), x in zip(PARAMETRELER, p, strict=True)
        if not math.isnan(x)
        and min(x - a, u - x) < 0.01 * (u - a)
        and not (ad.startswith("Suyun") and x < 1)
    ]
    if sinirda:
        uyarilar.append(
            f"Sınırına dayanan parametre: {', '.join(sinirda)}. Veri veya alan hatalı olabilir."
        )
    denge = (
        yagis.sum()
        - r["buharlasma_mm"][:, 0].sum()
        + r["alisveris_mm"][:, 0].sum()
        - r["akis_mm"][:, 0].sum()
        - r["depo_artisi_mm"][0]
    )
    gun_adi = [(ilk + timedelta(days=i)).isoformat() for i in range(n)]
    return {
        "parametreler": [
            {
                "ad": ad,
                "birim": birim,
                "deger": None if math.isnan(x) else float(x),
                "alt": a,
                "ust": u,
            }
            for (ad, birim, a, u), x in zip(PARAMETRELER, p, strict=True)
        ],
        "kar": kar,
        "adaylar": [{"kar": k, "dogrulama_puani": x} for x, k, *_ in adaylar],
        "donemler": {d: [gun_adi[x.start], gun_adi[x.stop - 1]] for d, x in donem.items()},
        "olculer": olcu,
        "karar": karar,
        "bant_kapsama": float(ic[dolu[s]].mean()),
        "denge_hatasi_mm": float(denge),
        "yillik": {
            "yagis_mm": float(yagis.sum() / n * 365.25),
            "buharlasma_mm": float(r["buharlasma_mm"].sum() / n * 365.25),
            "alisveris_mm": float(r["alisveris_mm"].sum() / n * 365.25),
            "akis_mm": float(r["akis_mm"].sum() / n * 365.25),
        },
        "akis_orani": akis_orani,
        "gunler": gun_adi[s],
        "gozlem": [None if math.isnan(x) else float(x) for x in gozlem[s]],
        "tahmin": q[s].tolist(),
        "az": az[s].tolist(),
        "cok": cok[s].tolist(),
        # Kullanılmaması gereken modelin değeri aylık ortalamaya karışmaz
        "aylik_m3s": _aylik(ilk, gozlem if karar == "kullanma" else np.where(dolu, gozlem, q)),
        "aylik_model_gunu": 0 if karar == "kullanma" else int((~dolu[ISINMA:]).sum()),
        "senaryolar": _kuraklik(p, yagis, sicaklik, ilk, enlem, m3s),
        "uyarilar": uyarilar,
    }


def _aylik(ilk: date, q: np.ndarray) -> list[float | None]:
    """Isınma yılından sonraki günlerin aylık ortalaması; hiç değeri olmayan ay None."""
    ay = np.array([(ilk + timedelta(days=i)).month for i in range(ISINMA, len(q))])
    aylar = [q[ISINMA:][ay == a] for a in range(1, 13)]
    return [None if np.isnan(x).all() else float(np.nanmean(x)) for x in aylar]


def _kuraklik(p, yagis, sicaklik, ilk, enlem, m3s) -> list[dict]:
    """Aynı parametrelerle daha az yağış ve daha sıcak hava. İklim tahmini değil, dayanıklılık denemesi."""
    sonuc = []
    for ad, kat, isi in (
        ("Bugünkü iklim", 1.0, 0.0),
        ("Yağış %10 az", 0.9, 0.0),
        ("Yağış %20 az", 0.8, 0.0),
        ("2 °C sıcak", 1.0, 2.0),
        ("Yağış %20 az, 2 °C sıcak", 0.8, 2.0),
    ):
        t = sicaklik + isi
        q = calistir(p[:, None], kat * yagis, olasi_buharlasma_mm(t, ilk, enlem), t)["akis_mm"]
        q = q[ISINMA:, 0] * m3s
        sonuc.append(
            {"ad": ad, "ortalama_m3s": float(q.mean()), "q95_m3s": float(np.quantile(q, 0.05))}
        )
    return sonuc
