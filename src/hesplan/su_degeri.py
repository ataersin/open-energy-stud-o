"""Gölde saklanan suyun değeri: yağış belirsizken bugün mü kullanmalı, sonra mı?

Haftalık stokastik dinamik programlama. Durum: göl hacmi ve akışın sınıfı (kuraktan suluya).
Yöntem ve sınırları: docs/kararlar/0022-suyun-degeri.md
"""

import math
from datetime import date
from statistics import NormalDist

import numpy as np

from hesplan import kot
from hesplan.denetim import SenaryoHatasi, _sayi
from hesplan.fizibilite import yil_fiyati

HAFTA = 52
SAAT = 168
SINIF = 5
NORMAL = NormalDist()


def siniflar(degisim: float, sureklilik: float) -> tuple[np.ndarray, np.ndarray]:
    """Eşit olasılıklı akış sınıfları: (ortalamaya oran, haftadan haftaya geçiş olasılığı).

    Akışın ortalamaya oranı lognormaldir; logaritması birinci dereceden kendine bağlıdır."""
    n = 200
    u = (np.arange(SINIF * n) + 0.5) / (SINIF * n)
    x = np.array([NORMAL.inv_cdf(p) for p in u])
    s = math.sqrt(math.log(1 + degisim**2))
    oran = np.exp(s * x - s * s / 2).reshape(SINIF, n).mean(axis=1)
    sinir = [NORMAL.inv_cdf(k / SINIF) for k in range(1, SINIF)]
    art = math.sqrt(1 - sureklilik**2)
    gecis = np.zeros((SINIF, SINIF))
    for i, grup in enumerate(x.reshape(SINIF, n)):
        birikim = [np.mean([NORMAL.cdf((b - sureklilik * y) / art) for y in grup]) for b in sinir]
        gecis[i] = np.diff([0.0, *birikim, 1.0])
    return oran / oran.mean(), gecis


class _Model:
    def __init__(self, g: dict):
        self.akis, self.can, self.tur, self.en_az, self.en_cok, *_ = kot._temel(g)
        if self.en_cok - self.en_az < 1e-6:
            raise SenaryoHatasi("Bu santralde su saklanacak göl hacmi yok")
        degisim, sureklilik = g.get("akis_degisimi", 0.5), g.get("akis_surekliligi", 0.8)
        for ad, x, a, b in (
            ("Akışın değişkenliği", degisim, 0, 2),
            ("Akışın sürekliliği", sureklilik, 0, 0.99),
        ):
            _sayi(ad, x)
            if not a <= x <= b:
                raise SenaryoHatasi(f"{ad} %{100 * a:g} ile %{100 * b:g} arasında olmalı")
        self.oran, self.gecis = siniflar(degisim, sureklilik)
        fiyat, _ = yil_fiyati(g.get("ptf"), g.get("ortalama_fiyat_tl_mwh"))
        haftalar = np.sort(fiyat.ravel()[: HAFTA * SAAT].reshape(HAFTA, SAAT), axis=1)[:, ::-1]
        self.birikim = np.c_[np.zeros(HAFTA), np.cumsum(np.maximum(haftalar, 0), axis=1)]  # TL/MW
        gun = np.arange(365) // 7
        self.q = np.array([self.akis[gun == h].mean() for h in range(HAFTA)])
        self.cs = np.array([self.can[gun == h].mean() for h in range(HAFTA)])
        self.k = SAAT * 3600 / 1e6  # 1 m3/s bir haftada hm3
        self.S = np.linspace(self.en_az, self.en_cok, 61)
        t, egri = g["santral"], g.get("dusu_egrisi")
        self.mw_debi = 9.81e-3 * t["net_dusu_m"] * t["verim"]
        self.mw_debi *= 1 - t.get("iletim_kaybi_orani", 0)
        if egri:
            v, z = np.asarray(egri, float).T
            self.dusu = lambda s: np.interp(s, v, z) / t["net_dusu_m"]
        else:
            self.dusu = lambda s: np.ones_like(s)

    def adim(self, h: int, s, oran):
        """Can suyu bırakıldıktan sonra türbinle göl arasında paylaşılacak su, hm3."""
        q = self.q[h] * oran
        can = np.minimum(self.cs[h], q)
        return s + (q - can) * self.k

    def gelir(self, h: int, s, su, sonra):
        """Haftada su hm3 türbinlenirse gelir: su en pahalı saatlere gider."""
        saat = np.clip(su / (self.tur * 0.0036), 0, SAAT)
        tl = np.interp(saat, np.arange(SAAT + 1), self.birikim[h])
        return tl * self.tur * self.mw_debi * self.dusu((s + sonra) / 2)

    def coz(self, oran, gecis, tur_sayisi=60, tol=1e-4):
        """Yıl yıl geriye çözüm; değer farkları durunca biter. (değer, politika) [hafta, s, sınıf]"""
        n, m = len(self.S), len(oran)
        deger = np.zeros((n, m))
        V, P = np.zeros((HAFTA, n, m)), np.zeros((HAFTA, n, m))
        kapasite = self.tur * self.k
        for yil in range(tur_sayisi):
            onceki = V[0] - V[0].min()
            for h in range(HAFTA - 1, -1, -1):
                beklenen = deger @ gecis.T  # bu haftanın sınıfından sonraki haftaya
                var = self.adim(h, self.S[:, None], oran[None, :])  # (n, m)
                sonra = self.S[:, None, None]  # aday
                su = np.clip(var[None] - sonra, 0, kapasite)
                uygun = var[None] - sonra >= -1e-9
                toplam = self.gelir(h, self.S[None, :, None], su, sonra) + beklenen[:, None, :]
                toplam = np.where(uygun, toplam, -np.inf)
                # Hiçbir adaya yetmeyen su: göl en alttadır
                en = toplam.argmax(axis=0)
                deger = np.take_along_axis(toplam, en[None], 0)[0]
                deger = np.where(np.isfinite(deger), deger, beklenen[0][None, :])
                V[h], P[h] = deger, self.S[en]
            deger = deger - deger.min()
            if yil and np.abs((V[0] - V[0].min()) - onceki).max() <= tol * max(1.0, onceki.max()):
                break
        return V, P

    def benzet(self, P, siniflar_, oranlar, bas, h0=0):
        """Politikayı akış yolları üstünde yürütür: (gelir TL/yol, hacim[hafta, yol], savak hm3)."""
        yol = siniflar_.shape[1]
        s, gelir, savak = np.full(yol, float(bas)), np.zeros(yol), np.zeros(yol)
        iz = np.zeros((len(siniflar_) + 1, yol))
        iz[0] = s
        for t, c in enumerate(siniflar_):
            h = (h0 + t) % HAFTA
            var = self.adim(h, s, oranlar[c])
            p = P[h][:, c] if P.shape[2] > 1 else np.repeat(P[h], yol, axis=1)
            x = np.clip((s - self.S[0]) / (self.S[1] - self.S[0]), 0, len(self.S) - 1 - 1e-9)
            i = x.astype(int)
            j = np.arange(yol)
            hedef = p[i, j] + (x - i) * (p[i + 1, j] - p[i, j])
            su = np.clip(var - hedef, 0, np.minimum(self.tur * self.k, var - self.en_az))
            sonra = var - su
            tasan = np.maximum(0, sonra - self.en_cok)
            sonra -= tasan
            gelir += self.gelir(h, s, su, sonra)
            savak += tasan
            s = np.maximum(sonra, self.en_az)
            iz[t + 1] = s
        return gelir, iz, savak

    def yollar(self, adet, uzunluk, rng, ilk=None):
        birikim = np.cumsum(self.gecis, axis=1)
        c = np.full(adet, ilk) if ilk is not None else rng.integers(0, SINIF, adet)
        sonuc = np.zeros((uzunluk, adet), int)
        for t in range(uzunluk):
            sonuc[t] = c
            c = np.minimum((rng.random(adet)[:, None] > birikim[c]).sum(axis=1), SINIF - 1)
        return sonuc


def su_degeri(g: dict) -> dict:
    m = _Model(g)
    bugun = date.fromisoformat(g["baslangic"])
    h0 = min(HAFTA - 1, (bugun.timetuple().tm_yday - 1) // 7)
    s0 = g["hacim_hm3"]
    _sayi("Göl hacmi", s0)
    if not m.en_az - 1e-9 <= s0 <= m.en_cok + 1e-9:
        raise SenaryoHatasi("Göl hacmi en az ile en çok hacim arasında olmalı")
    V, P = m.coz(m.oran, m.gecis)
    _, P_orta = m.coz(np.ones(1), np.ones((1, 1)))  # yağışı ortalama sanan işletme

    bugunku = g.get("bugunku_akis_m3s")
    oran0 = bugunku / m.q[h0] if bugunku is not None and m.q[h0] > 0 else 1.0
    sinif = int(np.abs(np.log(np.maximum(m.oran, 1e-9)) - math.log(max(oran0, 1e-9))).argmin())

    # Marjinal değer: 1 hm3 daha saklamanın getirisi, TL/MWh karşılığı
    mwh_hm3 = m.mw_debi / 0.0036 * m.dusu(m.S)
    turev = np.gradient(V, m.S, axis=1) / mwh_hm3[None, :, None]
    orta_h = [int((365 / 12 * (a + 0.5)) // 7) for a in range(12)]
    simdi = float(np.interp(s0, m.S, turev[h0, :, sinif]))

    rng = np.random.default_rng(1)
    c = m.yollar(400, 3 * HAFTA, rng)
    sonuc = {}
    for ad, politika in (("belirsiz", P), ("ortalama", P_orta)):
        gelir, iz, savak = m.benzet(politika, c, m.oran, (m.en_az + m.en_cok) / 2)
        ilk, _, ilk_s = m.benzet(politika, c[:HAFTA], m.oran, (m.en_az + m.en_cok) / 2)
        yillik = (gelir - ilk) / 2
        sonuc[ad] = {
            "gelir_tl": float(yillik.mean()),
            "kotu_tl": float(np.quantile(yillik, 0.1)),
            "savak_hm3": float((savak - ilk_s).mean() / 2),
        }
        if ad == "belirsiz":
            yil = iz[HAFTA : 2 * HAFTA]
            bant = np.quantile(yil, [0.1, 0.5, 0.9], axis=1)

    ileri = m.yollar(400, 26, rng, sinif)
    _, iz, _ = m.benzet(P, ileri, m.oran, s0, h0)
    yakin = np.quantile(iz, [0.1, 0.5, 0.9], axis=1)
    bu_hafta = m.birikim[h0]
    fiyatlar = np.diff(bu_hafta)
    # Bu haftanın kararı doğrudan politikadan: bırakılacak su kaç tam yük saatidir?
    var = float(m.adim(h0, s0, oran0))
    hedef = float(np.interp(s0, m.S, P[h0, :, sinif]))
    su = min(max(0.0, var - hedef), m.tur * m.k, max(0.0, var - m.en_az))
    calis = round(su / (m.tur * 0.0036))
    return {
        "bugun_tl_mwh": simdi,
        "hafta_ortalama_tl_mwh": float(fiyatlar.mean()),
        "hafta_en_pahali_tl_mwh": float(fiyatlar[0]),
        "calisma_saati": calis,
        "esik_tl_mwh": float(fiyatlar[max(0, min(SAAT, calis) - 1)]),
        "depo_gun": (m.en_cok - m.en_az) / max(1e-9, m.akis.mean() * kot.HM3_GUN),
        "akis_sinifi": sinif,
        "tablo": [
            {
                "doluluk": float(d),
                "deger": [
                    float(
                        np.interp(m.en_az + d * (m.en_cok - m.en_az), m.S, turev[h, :, SINIF // 2])
                    )
                    for h in orta_h
                ],
            }
            for d in (1.0, 0.8, 0.6, 0.4, 0.2, 0.0)
        ],
        "bant": {"p10": bant[0], "p50": bant[1], "p90": bant[2]},
        "yakin": {"p10": yakin[0], "p50": yakin[1], "p90": yakin[2]},
        "sonuc": sonuc,
        "kazanc_tl": sonuc["belirsiz"]["gelir_tl"] - sonuc["ortalama"]["gelir_tl"],
        "hedef_hm3": {
            str(d): float(np.interp(d / 7, np.arange(27), yakin[1])) for d in (1, 3, 7, 30)
        },
    }
