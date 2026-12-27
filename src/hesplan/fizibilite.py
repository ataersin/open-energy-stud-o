"""Bir HES yerinin ön fizibilitesi: yıllık üretim, gelir, maliyet ve boyut seçimi.

Kurallar, kaynaklar ve kabuller: docs/kararlar/0008-fizibilite.md
"""

import math
from contextlib import contextmanager
from dataclasses import asdict, dataclass, replace
from datetime import timedelta

import numpy as np
from scipy import sparse

from hesplan import fiyat, iptal, su_yolu
from hesplan.cozucu import linprog
from hesplan.denetim import SenaryoHatasi, _sayi
from hesplan.ekonomi import Proje, degerlendir, karlilik
from hesplan.gunluk_akis import AY, AY_SON, ay_ici_degisim, gunlere_dagit, yil_paylari
from hesplan.havza import hat_kaybi
from hesplan.kuyruksuyu import Dere, dere_denetle, dere_derinligi
from hesplan.makine import boru_kaybi_m, kuyruksuyundan_bagimsiz, santral_gucu_mw
from hesplan.senaryo import Santral, _dusu_egrisi
from hesplan.uniteler import (
    guc_egrileri,
    olceklenmis,
    ortalama_verim,
    toplam_debi_m3s,
    uniteleri_denetle,
)

ADIM_SAAT = 3  # yıl bu adımla planlanır
DUSU_TURU = 6  # değişken düşüde en çok yeniden çözüm
CELIK_GERILMESI_PA = 140e6
CELIK_KG_M3 = 7850
PURUZLULUK_MM = 0.1
TUNEL_PURUZU_MM = 1.0  # beton kaplama
TUNEL_KAZI_PAYI_M = 0.6  # kaplama için kazı çapı, iç çaptan bu kadar büyük
TUNEL_EN_AZ_CAP_M = 2.2  # makine girebilsin diye en küçük iç çap
TEPE_M = {"beton": 6.0, "dolgu": 8.0}
TABAN_ORANI = 0.8
EGIM_TOPLAMI = 3.5
EGRI_NOKTASI = 40  # debi-güç eğrisinin aralık sayısı
EGRI_HATASI = 1e-3  # seyreltilen eğrinin en büyük güce oranla hatası
EN_COK_KAYIP = 0.10  # önerilen boruda tam debi kaybı / düşü
EN_COK_HIZ_M_S = 7.0
EN_COK_TUNEL_HIZI_M_S = 5.0  # beton kaplama aşınmasın
EN_GENIS_CAP_M = 20.0
DEBI_KATLARI = (0.5, 0.75, 1.0, 1.25, 1.5, 2.0, 2.5, 3.0)  # türbin debisi / ortalama akış
TAM_ADAY = 4  # tasarım taramasında kendi çapıyla yeniden çözülen aday sayısı
# Birim maliyet kabulleri, ABD doları. Kullanıcı değiştirir.
BIRIM = {
    "beton_usd_m3": 130.0,
    "dolgu_usd_m3": 14.0,
    "celik_usd_kg": 4.5,
    "tunel_usd_m3": 300.0,  # kazı, destek ve kaplama birlikte
    "elektromekanik_usd_kw": 450.0,  # 60 MW, 100 m, 2 ünite için; ölçeği birim_maliyet verir
    "santral_yapisi_usd_kw": 250.0,  # aynı
    "hat_usd_km": 150_000.0,
    "sabit_usd": 1_000_000.0,
    "diger_orani": 0.35,
    "isletme_orani": 0.025,
}
# Yazılmayan maliyetlerin ölçeği (0061). kW başına maliyet güç ve düşü arttıkça azalır.
OLCEK_MW, OLCEK_DUSU_M, OLCEK_UNITE = 60.0, 100.0, 2
GUC_USSU = -0.2366  # Alvarado-Ancieta (2009): elektromekanik = 1,1948 x P^0,7634 milyon USD
DUSU_USSU = -0.12  # Ogayar ve Vidal (2009): Kaplan -0,114, Francis -0,127


class SavakYetmez(SenaryoHatasi):
    """Yazılan savak kapasitesiyle yılın suyu geçirilemiyor."""


class YolSigmaz(SenaryoHatasi):
    """Hiçbir çap hız ve kayıp sınırına uymuyor."""


def ay_serisi(aylik) -> np.ndarray:
    """Aylık ortalamalardan 365 günlük seri; ay ortaları arasında doğrusal, ay toplamı korunur."""
    a = np.asarray(aylik, float)
    if a.shape != (12,) or not np.isfinite(a).all() or a.min() < 0:
        raise SenaryoHatasi("Aylık akış 12 tane negatif olmayan sayı olmalı")
    return _aydan_gune(a)


def _aydan_gune(a: np.ndarray) -> np.ndarray:
    orta = np.array([(b + s) / 2 for b, s in zip((0, *AY_SON[:-1]), AY_SON, strict=True)])
    x = np.concatenate([[orta[-1] - 365], orta, [orta[0] + 365]])
    y = np.interp(np.arange(365) + 0.5, x, np.concatenate([a[-1:], a, a[:1]]))
    toplam = np.bincount(AY, y, 12) / np.bincount(AY)
    if a.min() < 0:  # eksi fiyat: işaret değişirken oran anlamsızdır, ay ortalaması farkla korunur
        return y + (a - toplam)[AY]
    return y * np.divide(a, toplam, out=np.zeros(12), where=toplam > 0)[AY]


HAFTA_SONU_EN_AZ_GUN = 56  # daha kısa geçmişte hafta sonu farkı güvenilmez


def yil_fiyati(ptf: dict | None, ortalama_tl_mwh: float | None) -> tuple[np.ndarray, str]:
    """Ocaktan başlayan 365 x 24 fiyat ve kaynağı."""
    ornek = not ptf
    if ornek:
        if ortalama_tl_mwh is None:
            raise SenaryoHatasi("Gelir için PTF geçmişi veya ortalama fiyat gerekli")
        ptf = fiyat.sentetik_gecmis()
    g = fiyat.gecmis_kur(ptf)
    ay_saat, hepsi = np.zeros((12, 24)), np.asarray(g.fiyat)
    oran = None if ornek else _gun_tipi_orani(g)
    if oran is not None:  # ayın düzeyi, içindeki hafta sonu sayısından etkilenmesin
        hepsi = hepsi / oran[0][oran[1]]
    ilk = g.son.date() - timedelta(days=len(hepsi))  # g.son, son günün ertesi
    aylar = np.array([(ilk + timedelta(days=i)).month - 1 for i in range(len(hepsi))])
    for ay in range(12):
        secim = hepsi[aylar == ay]
        ay_saat[ay] = secim.mean(axis=0) if len(secim) else hepsi.mean(axis=0)
    kaynak = "PTF geçmişinin ay ve saat ortalamaları"
    if len(hepsi) < 365:
        kaynak += "; geçmiş bir yıldan kısa olduğu için eksik aylarda genel ortalama"
    if ptf.get("sentetik"):
        kaynak = "uydurma gün içi biçim" if ornek else "uydurma PTF geçmişi"
    if ortalama_tl_mwh is not None:
        _sayi("Ortalama fiyat", ortalama_tl_mwh)
        ort = float(ay_saat[AY].mean())
        if ort > 0:
            ay_saat = ay_saat * ortalama_tl_mwh / ort
        kaynak += ", yazılan ortalamaya ölçeklenmiş"
    # Aydan aya sıçramasın: her saatin fiyatı ay ortaları arasında yumuşak geçer
    yil = np.column_stack([_aydan_gune(ay_saat[:, s]) for s in range(24)])
    if oran is None:
        return yil, kaynak
    haftanin_gunu = (3 + np.arange(365)) % 7  # 2026 gibi perşembe başlar
    yil *= oran[0][np.maximum(0, haftanin_gunu - 4)]
    return yil, kaynak + "; hafta içi, cumartesi ve pazar farkıyla"


def _gun_tipi_orani(g: fiyat.Gecmis) -> tuple[np.ndarray, np.ndarray] | None:
    """Hafta içi, cumartesi ve pazar saatlerinin (3 x 24) ortalama haftaya oranı ve günlerin tipi."""
    tip = fiyat._gun_tipi(g.ilk_gun, len(g.fiyat))
    if len(tip) < HAFTA_SONU_EN_AZ_GUN or any((tip == k).sum() < 4 for k in range(3)):
        return None
    tipik = np.array([g.fiyat[tip == k].mean(axis=0) for k in range(3)])
    hafta = (5 * tipik[0] + tipik[1] + tipik[2]) / 7
    # Sıfıra yakın saatte oran anlamsız büyür; orada bütün günler aynı sayılır
    var = hafta > 0.1 * max(float(hafta.mean()), 1e-9)
    return np.where(var, np.clip(tipik / np.where(var, hafta, 1), 0.1, 3), 1.0), tip


def govde_hacmi_m3(
    tip: str,
    yukseklik_m: float,
    tepe_boyu_m: float,
    taban_orani: float | None = None,
    egim_toplami: float | None = None,
) -> float:
    """V biçimli vadide baraj gövdesi. Beton ağırlık: tepe 6 m, taban `taban_orani` x yükseklik;
    dolgu: tepe 8 m, iki yüzün eğimlerinin toplamı (yatay/düşey) `egim_toplami`."""
    h, b = yukseklik_m, tepe_boyu_m
    if tip == "beton":
        return b * ((taban_orani or TABAN_ORANI) / 2 * h**2 / 3 + TEPE_M[tip] / 2 * h)
    if tip == "dolgu":
        return b * ((egim_toplami or EGIM_TOPLAMI) / 2 * h**2 / 3 + TEPE_M[tip] / 2 * h)
    raise SenaryoHatasi("Baraj tipi beton veya dolgu olmalı")


def et_kalinligi_m(cap_m: float, dusu_m: float) -> float:
    """%30 su darbesi payıyla çember gerilmesi veya taşıma için en az (D + 0,5)/400."""
    basinc = 1.3 * 1000 * 9.81 * dusu_m
    return max((cap_m + 0.5) / 400, basinc * cap_m / (2 * CELIK_GERILMESI_PA))


def boru_agirligi_kg(cap_m: float, boy_m: float, brut_dusu_m: float) -> float:
    """Et kalınlığı: %30 su darbesi payıyla çember gerilmesi veya taşıma için (D + 0,5)/400."""
    # Boru boyunca doğrusal artan basıncın ortalaması
    kalinlik = et_kalinligi_m(cap_m, brut_dusu_m / 2)
    return math.pi * cap_m * kalinlik * boy_m * CELIK_KG_M3


def _dere(g: dict) -> dict | None:
    """Santralin çıkışındaki dere yatağı; yazılmamışsa kuyruksuyu sabit sayılır."""
    d = g.get("dere")
    if not d:
        return None
    dere_denetle(d)
    # Pelton çarkı kuyruksuyunun üstünde döner: su yükselince düşü değişmez
    return None if kuyruksuyundan_bagimsiz(g["santral"].get("makine") or {}) else d


def _oku(g: dict) -> dict:
    s = g["santral"]
    makine = s.get("makine") or {}
    brut, tam = s["net_dusu_m"], s["turbin_maks_m3s"]
    for ad, x in (("Düşü", brut), ("Türbin debisi", tam), ("Verim", s["verim"])):
        _sayi(ad, x)
        if x <= 0:
            raise SenaryoHatasi(f"{ad} pozitif olmalı")
    return {
        "brut": brut,
        "debi": tam,
        "verim": s["verim"],
        "cap": makine.get("boru_capi_m"),
        "adet": makine.get("boru_adedi") or 1,
        "isale": (makine.get("isale_capi_m"), makine.get("isale_boyu_m")),
        "isale_puruz": makine.get("isale_puruzlulugu_mm") or TUNEL_PURUZU_MM,
        "boy": makine.get("boru_boyu_m"),
        "kayip": makine.get("boru_kaybi_m") or 0.0,
        "puruz": makine.get("boru_puruzlulugu_mm") or PURUZLULUK_MM,
        "yerel_k": makine.get("yerel_kayip_k") or 0.0,
        "dere": _dere(g),
        "ort_akis": float(np.mean(g["akis_m3s"])) if g.get("akis_m3s") is not None else 0.0,
        "sicaklik": 15.0 if makine.get("su_sicakligi_c") is None else makine["su_sicakligi_c"],
    }


def _boru_kaybi(o: dict, debi: float, cap: float | None) -> float:
    tunel = _isale_kaybi(o, debi)
    if cap and o["boy"]:
        bir = debi / o["adet"]
        return tunel + boru_kaybi_m(bir, cap, o["boy"], o["puruz"], o["yerel_k"], o["sicaklik"])
    return tunel + o["kayip"] * (debi / o["debi"]) ** 2


def cap_yuvarla(cap: float) -> float:
    """Yukarı yuvarlanan çap, m: sınırdaki çap yuvarlanınca sınırı aşmaz."""
    adim = 0.05 if cap < 1 else 0.1
    return round(max(0.2, math.ceil(cap / adim - 1e-6) * adim), 2)


def en_dar(sart, alt: float, ust: float) -> float | None:
    """`sart`ı sağlayan en küçük çap; şart çap büyüdükçe kolaylaşır. `ust` de sağlamıyorsa None."""
    if sart(alt):
        return alt
    if not sart(ust):
        return None
    for _ in range(50):
        orta = (alt + ust) / 2
        alt, ust = (alt, orta) if sart(orta) else (orta, ust)
    return ust


def tunel_uyar(o: dict, debi: float) -> bool:
    """Tünel tek başına hız ve toplam kayıp sınırını aşmıyor; tünel yoksa hep doğru."""
    cap = o["isale"][0]
    return not cap or (
        4 * debi / math.pi / cap**2 <= EN_COK_TUNEL_HIZI_M_S + 1e-9
        and _isale_kaybi(o, debi) <= EN_COK_KAYIP * o["brut"] + 1e-9
    )


def sinira_uyar(o: dict, debi: float, cap: float | None) -> bool:
    """Önerilebilen su yolu: boruda hız en çok 7 m/s, tünelde 5 m/s, toplam kayıp düşünün en çok %10'u (0061).
    Borunun çapı veya boyu yazılmadıysa tünelin hızına, tünel ile elle yazılan boru kaybının toplamına bakılır."""
    if not cap or not o["boy"]:
        kayip = _boru_kaybi(o, debi, None) if o["isale"][0] else 0.0
        return tunel_uyar(o, debi) and kayip <= EN_COK_KAYIP * o["brut"] + 1e-9
    hiz = 4 * debi / o["adet"] / math.pi / cap**2
    return (
        tunel_uyar(o, debi)
        and hiz <= EN_COK_HIZ_M_S + 1e-9
        and _boru_kaybi(o, debi, cap) <= EN_COK_KAYIP * o["brut"] + 1e-9
    )


def sinir_capi(o: dict, debi: float) -> float | None:
    """Sınırlara uyan en dar çap; 20 m bile uymuyorsa None."""
    cap = en_dar(lambda d: sinira_uyar(o, debi, d), 0.1, EN_GENIS_CAP_M)
    return cap and cap_yuvarla(cap)


def _isale_kaybi(o: dict, debi: float) -> float:
    cap, boy = o["isale"]
    return boru_kaybi_m(debi, cap, boy, o["isale_puruz"], 0.0, o["sicaklik"]) if cap else 0.0


def _kayip(o: dict, debi: float, cap: float | None) -> float:
    """Tam debide boru kaybı ve kuyruksuyunun ortalama akıştakinden yükselmesi, m."""
    return _boru_kaybi(o, debi, cap) + _kuyruk_yukselmesi(o, debi)


def _kuyruk_yukselmesi(o: dict, debi: float) -> float:
    d = o["dere"]
    if not d:
        return 0.0
    n = (d["genislik_m"], d["egim"], d["manning"])
    return max(0.0, float(dere_derinligi(debi, *n) - dere_derinligi(o["ort_akis"], *n)))


def _yil_plani(
    debi,
    rez,
    akis,
    can,
    yil_f,
    dusu=None,
    kayip=0.0,
    egri=None,
    santral=None,
    bakim=None,
) -> dict:
    """Kendini tekrarlayan yılın geliri en yüksek su planı: her üç saatin türbin suyu.

    egri: debi-güç eğrisi (`_Guc`); yoksa güç debiyle orantılıdır. Eğri içbükey olduğu için doğru parçaları
    doğrusal programda kendiliğinden sırayla dolar: ucuz saatte verimli yük, pahalı saatte tam yük seçilir.
    dusu yoksa düşü sabittir. dusu = [[hm3, m], ...] ise güç,
    göl seviyesiyle değişir ve anma gücünü geçmez. Bu durumda gelir, su ile düşünün çarpımıdır:
    çarpım son planın çevresinde doğrusallaştırılır, çözülür ve iki planın en iyi karışımı alınır.
    Su kısıtları doğrusal olduğu için karışım da uygulanabilir bir plandır; gelir hiç azalmaz.

    santral: `can_suyu_yolu` ve `savak_maks_m3s` alanları, saatlik motordaki anlamıyla; yoksa can suyu
    türbinden geçmez, savak sınırsızdır.
    bakim: (adım maskesi, o adımlarda geçerli `_Guc` veya santral duruyorsa None); yalnız sabit düşüde."""
    kural = santral or {}
    baypas = kural.get("can_suyu_yolu", "baypas") == "baypas"
    savak_maks = kural.get("savak_maks_m3s")
    adim = 24 // ADIM_SAAT
    n, hm3 = 365 * adim, ADIM_SAAT * 0.0036
    f = yil_f.reshape(n, ADIM_SAAT).mean(axis=1)
    birim = sparse.identity(n, format="csr")
    onceki = sparse.csr_matrix((np.ones(n), (np.arange(n), (np.arange(n) - 1) % n)), (n, n))
    orta_hacim = (rez["min_hm3"] + rez["maks_hm3"]) / 2
    if egri is None:
        ref = float(np.interp(orta_hacim, *np.array(_dusu_egrisi(dusu)).T)) if dusu else kayip + 1
        net = ref - kayip
        egri = _Guc(
            debi * net, net, ref, np.array([0, debi]), np.array([0, debi * net]), np.full(2, net)
        )
    birim_mw = egri.guc[1] / egri.debi[1]  # ilk parçada 1 m3/s = 1 birim güç
    mw = egri.guc / birim_mw
    eksi, kapali = f < 0, np.zeros(n, bool) if bakim is None else bakim[0]
    az = bakim[1] if bakim else None
    gruplar = [  # adımlar ve o adımlarda geçerli debi-güç noktaları
        (~kapali & ~eksi, egri.debi, egri.guc),
        (~kapali & eksi, *egri.alt),
        *([(kapali & ~eksi, az.debi, az.guc), (kapali & eksi, *az.alt)] if az else []),
    ]
    gruplar = [x for x in gruplar if x[0].any()]
    parca = max((len(q) - 1 for _, q, _ in gruplar), default=1)
    egim, genislik = np.zeros((parca, n)), np.zeros((parca, n))
    for adimlar, q, p in gruplar:
        dq = np.diff(q)
        egim[: len(dq), adimlar] = (np.diff(p) / dq / birim_mw)[:, None]
        genislik[: len(dq), adimlar] = dq[:, None]
    tepe = int(np.argmax(mw))
    taban = np.vstack([np.zeros(n), np.cumsum(genislik, axis=0)[:-1]])
    esitlik = sparse.hstack([hm3 * birim] * (parca + 1) + [birim - onceki], format="csc")
    gelen = hm3 * np.repeat(akis - can if baypas else akis, adim)
    en_az_birak = {}
    if not baypas:  # can suyu türbinden veya savaktan bırakılır
        birak = sparse.hstack([-birim] * (parca + 1) + [0 * birim], format="csc")
        en_az_birak = {"A_ub": birak, "b_ub": -np.repeat(can, adim)}
    alt = np.r_[np.zeros((parca + 1) * n), np.full(n, rez["min_hm3"])]
    ust_hacim = np.full(n, rez["maks_hm3"])

    def coz(fiyat, hacim_degeri, tavan):
        """Her adımın toplam türbin debisi, savağı ve hacmi; bir de suyun değeri."""
        ust = np.clip(tavan - taban, 0, genislik).ravel()
        ust_savak = np.full(n, np.inf if savak_maks is None else savak_maks)
        for yontem in ("highs-ds", "highs-ipm"):  # çok büyük gölde ilki sayısal zorluğa takılabilir
            iptal.denetle()
            r = linprog(
                -np.r_[(egim * fiyat).ravel(), np.zeros(n), hacim_degeri],
                A_eq=esitlik,
                b_eq=gelen,
                bounds=np.c_[alt, np.r_[ust, ust_savak, ust_hacim]],
                **en_az_birak,
                method=yontem,
            )
            if r.status == 0:
                break
            if r.status == 2 and savak_maks is not None:
                raise SavakYetmez(
                    f"Savak kapasitesi ({savak_maks:g} m³/s) gelen fazla suyu geçirmeye yetmiyor. "
                    "Savağı, türbin debisini veya göl hacmini büyütün"
                )
        else:
            raise SenaryoHatasi("Yıllık plan çözülemedi. Hacim ve akış değerlerini denetleyin")
        x = r.x.reshape(parca + 2, n)
        return np.r_[x[:parca].sum(axis=0), x[parca:].ravel()], -r.eqlin.marginals

    def orta(x):  # adım ortasındaki hacim
        return (x[2 * n :] + np.roll(x[2 * n :], 1)) / 2

    tam = np.full(n, float(debi))
    x, deger = coz(ADIM_SAAT * f, np.zeros(n), tam)
    brut, sabit_oran = None, 1.0
    if dusu is not None and rez["maks_hm3"] > rez["min_hm3"]:
        v, h = np.array(_dusu_egrisi(dusu)).T
        if h[0] <= kayip:
            raise SenaryoHatasi("Göl en azdayken boru kaybı düşüyü bitiriyor. Boruyu büyütün")
        fark = 1e-3 * (v[-1] - v[0])

        def dusu_orani(q, hacim):
            """O adımdaki net düşünün, eğrinin çizildiği düşüdeki net düşüye oranı."""
            net = np.interp(q, egri.debi, egri.dusu)
            return 1 + (np.interp(hacim, v, h) - egri.brut) / net, net

        def gelir(x):
            # Anma düşüsünün üstünde jeneratör sınırı gücü keser
            guc = egri.anlik(x[:n], f) / birim_mw * dusu_orani(x[:n], orta(x))[0]
            return float((f * np.minimum(guc, mw[tepe])).sum())

        def dogrusal(q0, v0):
            oran, net = dusu_orani(q0, v0)
            guc = egri.anlik(q0, f) / birim_mw
            artis = np.interp(v0 + fark, v, h) - np.interp(v0 - fark, v, h)
            artis /= (np.minimum(v0 + fark, v[-1]) - np.maximum(v0 - fark, v[0])) * net
            kisik = guc * oran >= mw[tepe] * (1 - 1e-9)  # güç tavanında düşü artışı güç vermez
            pay = np.where(kisik, 0.0, f * guc * artis) / 2
            tavan = np.interp(mw[tepe] / np.maximum(oran, 1), mw[: tepe + 1], egri.debi[: tepe + 1])
            if savak_maks is not None:  # fazla su güç vermese de türbinden geçebilmeli
                tavan = tam
            return coz(ADIM_SAAT * f * oran, ADIM_SAAT * (pay + np.roll(pay, -1)), tavan)

        sabit = x
        # İkinci başlangıç: göl hep doluya yakın, türbin ortalama suyla çalışıyor
        dolu, dolu_deger = dogrusal(
            np.full(n, min(debi, float((akis - can if baypas else akis).mean()))),
            np.full(n, rez["maks_hm3"] - fark),
        )
        if gelir(dolu) > gelir(x):
            x, deger = dolu, dolu_deger
        for _ in range(DUSU_TURU):
            y, yeni_deger = dogrusal(x[:n], orta(x))
            paylar = np.linspace(0, 1, 21)
            gelirler = [gelir(x + a * (y - x)) for a in paylar]
            en = int(np.argmax(gelirler))
            if gelirler[en] <= gelirler[0] * (1 + 1e-5):
                break
            x, deger = x + paylar[en] * (y - x), yeni_deger
        brut = np.interp(orta(x), v, h)
        sabit_oran = gelir(sabit) / gelir(x) if gelir(x) > 0 else 1.0
        deger = deger / dusu_orani(x[:n], orta(x))[0]
    t, savak, hacim = np.maximum(x[:n], 0), np.maximum(x[n : 2 * n], 0), x[2 * n :]
    ay = np.repeat(AY, adim)
    return {
        "debi": t,
        "brut": brut,
        "fiyat": f,
        "ay": ay,
        "savak_hm3": np.bincount(ay, savak * hm3, 12),
        "hacim": hacim[np.searchsorted(ay, np.arange(12), side="right") - 1],
        "hacim_gun": hacim[adim - 1 :: adim],
        "saat": float((t > 1e-6).sum() * ADIM_SAAT),
        "sabit_oran": sabit_oran,  # göl seviyesini gözetmeyen planın geliri / bu planın geliri
        # Gölde fazladan duran suyun değeri, o anki düşüde üreteceği MWh başına TL. Fiyat bunu geçince
        # suyu türbine vermek, saklamaktan kârlıdır.
        "esik_tl_mwh": deger.reshape(365, adim).mean(axis=1) * 0.0036,
    }


def _aylik(plan: dict, guc: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Aylık enerji (MWh) ve gerçekleşme payından önceki gelir (TL)."""
    mwh = guc * ADIM_SAAT
    return np.bincount(plan["ay"], mwh, 12), np.bincount(plan["ay"], mwh * plan["fiyat"], 12)


def _saat_dagilimi(t, adim) -> np.ndarray:
    return np.repeat(t.reshape(365, adim).mean(axis=0), ADIM_SAAT)


def birim_maliyet(g: dict, o: dict, mw: float) -> dict:
    """Bu santralin birim maliyetleri. Kullanıcının yazdığı aynen kullanılır; yazmadıkları güç, düşü,
    ünite sayısı ve hat gerilimiyle ölçeklenir (0061)."""
    yazilan = {k: v for k, v in (g.get("birim") or {}).items() if v is not None}
    makine, kv = g["santral"].get("makine") or {}, (g.get("hat") or {}).get("kv")
    unite = len(makine.get("uniteler") or ()) or makine.get("unite_sayisi") or OLCEK_UNITE

    def sinirla(x, alt, ust):
        return min(ust, max(alt, x))

    kat = (max(mw, 1e-6) / OLCEK_MW) ** GUC_USSU * (o["brut"] / OLCEK_DUSU_M) ** DUSU_USSU
    olcekli = {
        "elektromekanik_usd_kw": sinirla(kat * (unite / OLCEK_UNITE) ** -GUC_USSU, 0.5, 4),
        "santral_yapisi_usd_kw": sinirla(kat, 0.5, 4),
        "sabit_usd": sinirla((mw / 10) ** 0.5, 0.2, 3),
        "hat_usd_km": 0.4 if kv and kv < 100 else 1.0,
    }
    return {k: v * olcekli.get(k, 1.0) for k, v in BIRIM.items()} | yazilan


def tunel_usd_m(cap_m: float, birim: dict) -> float:
    """Kaplamalı tünelin bir metresi, ABD doları: kazı kesiti x birim fiyat."""
    return math.pi / 4 * (cap_m + TUNEL_KAZI_PAYI_M) ** 2 * birim["tunel_usd_m3"]


def maliyet(g: dict, o: dict, debi: float, cap: float | None, mw: float) -> list[tuple[str, float]]:
    """Kalem kalem yatırım, ABD doları."""
    b = birim_maliyet(g, o, mw)
    for ad, x in b.items():
        _sayi(ad, x)
        if x < 0:
            raise SenaryoHatasi(f"{ad} negatif olamaz")
    baraj, hat = g.get("baraj") or {}, g.get("hat") or {}
    kalemler = []
    if baraj.get("yukseklik_m") and baraj.get("tepe_boyu_m"):
        tip = baraj.get("tip", "dolgu")
        egim = [baraj.get("memba_egimi"), baraj.get("mansap_egimi")]
        hacim = govde_hacmi_m3(
            tip,
            baraj["yukseklik_m"],
            baraj["tepe_boyu_m"],
            baraj.get("taban_orani"),
            (egim[0] or 1.9) + (egim[1] or 1.6) if any(egim) else None,
        )
        kalemler.append(("Baraj gövdesi", hacim * b[f"{tip}_usd_m3"]))
    if cap and o["boy"]:
        ag = o["adet"] * boru_agirligi_kg(cap, o["boy"], o["brut"])
        kalemler.append(("Cebri boru", ag * b["celik_usd_kg"]))
    if o["isale"][0]:
        kalemler.append(("Su tüneli", tunel_usd_m(o["isale"][0], b) * o["isale"][1]))
    kalemler += [
        ("Türbin, jeneratör, trafo", mw * 1000 * b["elektromekanik_usd_kw"]),
        ("Santral yapısı", mw * 1000 * b["santral_yapisi_usd_kw"]),
        ("İletim hattı", (hat.get("km") or 0) * b["hat_usd_km"]),
        ("Yol, şantiye, sabit işler", b["sabit_usd"]),
    ]
    ara = sum(x for _, x in kalemler)
    kalemler.append(("Proje, arazi, beklenmeyen", ara * b["diger_orani"]))
    return kalemler


def yatirim_yillik_pay(g: dict, vergi_var: bool = True) -> float:
    """1 TL yatırımın yıllık gelire eşdeğeri: inşaat ve gelir yılları Kârlılık hesabındakiyle aynıdır.
    `vergi_var`: proje vergi ödüyorsa gelirin vergisi düşülür, amortisman ve işletme gideri vergiyi azaltır."""
    p = _ekonomi(g, 1.0, 0.0, 0.0, 0.0)
    v, r = p.vergi_orani if vergi_var else 0.0, p.iskonto_orani
    insaat = math.fsum(x / (1 + r) ** t for t, x in enumerate(p.yatirim_tl))
    gelir = math.fsum((1 + r) ** -(len(p.yatirim_tl) + n) for n in range(p.omur_yil))
    isletme = {**BIRIM, **{k: x for k, x in (g.get("birim") or {}).items() if x is not None}}
    return insaat / gelir - v / p.omur_yil + isletme["isletme_orani"] * (1 - v)


def _ekonomi(g: dict, yatirim_tl: float, enerji: float, gelir: float, isletme: float) -> Proje:
    e = g.get("ekonomi") or {}
    pay = {1: (1.0,), 2: (0.5, 0.5)}.get(e.get("insaat_yil", 3), (0.3, 0.4, 0.3))
    return Proje(
        ad="fizibilite",
        yatirim_tl=tuple(yatirim_tl * p for p in pay),
        omur_yil=e.get("omur_yil", 40),
        yillik_enerji_mwh=enerji,
        ortalama_fiyat_tl_mwh=gelir / enerji if enerji > 0 else 0.0,
        iskonto_orani=e.get("iskonto_orani", 0.08),
        sabit_gider_tl_yil=isletme,
        vergi_orani=e.get("vergi_orani", 0.25),
    )


def _kur(g: dict) -> float:
    kur = g.get("kur_tl_usd")
    _sayi("Dolar kuru", kur)
    if kur <= 0:
        raise SenaryoHatasi("Dolar kuru pozitif olmalı")
    return kur


def _girdi(g: dict):
    akis = ay_serisi(g["akis_m3s"])
    if (cv := ay_ici_degisim(g.get("akis_degisim"))) is not None:
        akis = gunlere_dagit(akis, cv)
    ort = float(akis.mean())
    can = np.minimum(akis, g.get("can_suyu_orani", 0.1) * ort)
    yil_f, kaynak = yil_fiyati(g.get("ptf"), g.get("ortalama_fiyat_tl_mwh"))
    return akis, can, yil_f, kaynak


def _yillar(g: dict) -> list[tuple[float, float]]:
    """Üretimin ortalandığı yıllar: (akış katı, payı). Akış değişimi verilmemişse tek normal yıl."""
    return yil_paylari(g.get("yil_katlari")) if g.get("akis_degisim") else [(1.0, 1.0)]


def _yil_carpani(yillar, uretim) -> tuple[float, float]:
    """Kurak, normal ve sulu yılların ortalama enerjisi ve geliri / normal yılınki.

    uretim(kat): akışı kat kadar olan yılın (enerji, gelir) çifti."""
    if len(yillar) == 1:
        return 1.0, 1.0
    degerler = [(pay, uretim(kat)) for kat, pay in yillar]
    normal = degerler[0][1]  # ilk sıradaki normal yıl
    return tuple(
        sum(p * x[i] for p, x in degerler) / normal[i] if normal[i] else 1.0 for i in (0, 1)
    )


@dataclass(frozen=True)
class _Guc:
    """Türbin debisinden (m3/s) satış noktasındaki güç (MW); içbükey. Verim tam yüke doğru hızla
    düşüyorsa tepeden sonra azalır, ama eğri türbinin geçirebildiği son debiye kadar sürer."""

    mw: float  # en büyük güç, iletim kaybından önce
    net: float  # tam debide net düşü, m
    brut: float
    debi: np.ndarray  # eğrinin noktaları; aralar doğrusal
    guc: np.ndarray
    dusu: np.ndarray  # o debideki net düşü, m
    alt_zarf: tuple[np.ndarray, np.ndarray] | None = None  # debi, güç; yoksa 0-tam yük doğrusu

    @property
    def alt(self) -> tuple[np.ndarray, np.ndarray]:
        """Aynı suyu en az üretimle geçiren çalışma: eksi fiyatlı saatlerin dışbükey eğrisi."""
        return self.alt_zarf or (self.debi[[0, -1]], self.guc[[0, -1]])

    def anlik(self, debi: np.ndarray, fiyat: np.ndarray) -> np.ndarray:
        """Anma düşüsündeki güç, MW. Fiyat eksiyse aynı su en az üretimle geçirilir."""
        return np.where(fiyat < 0, np.interp(debi, *self.alt), np.interp(debi, self.debi, self.guc))

    def uret(self, plan: dict, bakim=None) -> np.ndarray:
        """Planın her üç saatteki gücü, MW. Göl seviyesi değişiyorsa net düşüyle orantılanır."""
        guc = self.anlik(plan["debi"], plan["fiyat"])
        if bakim is not None:
            kapali, az = bakim
            guc[kapali] = az.anlik(plan["debi"][kapali], plan["fiyat"][kapali]) if az else 0.0
        if plan["brut"] is None:
            return guc
        net = np.interp(plan["debi"], self.debi, self.dusu)
        return np.minimum(guc * (net + plan["brut"] - self.brut) / net, self.guc.max())


def _guc(
    o: dict,
    debi: float,
    cap: float | None,
    g: dict,
    acik_unite: int | None = None,
    bakimda: str | None = None,
) -> _Guc | None:
    """Boru kaybı düşüye göre çok büyükse None.

    Türbin seçiliyse eğri saatlik motorun kendisinden (`santral_gucu_mw`) gelir.
    acik_unite: bakımda çalışabilen eş ünite sayısı; yoksa hepsi. bakimda: farklı ünitelerde bakımdaki
    ünitenin kimliği. Yıllık hesapta öbür ünitelerin bugünkü arıza veya bakımı sayılmaz."""
    net = o["brut"] - _kayip(o, debi, cap)
    if net <= o["brut"] / 2:
        return None
    makine = g["santral"].get("makine")
    if makine and _boru_kaybi(o, debi, cap) >= o["brut"] / 3:  # saatlik motor da kabul etmez
        return None
    farkli = bool(makine and makine.get("uniteler"))
    if farkli:
        q, mw, dusu, alt = _farkli_egri(o, debi, cap, makine, None)
    elif not makine:
        q = np.array([0.0, debi])
        dusu, mw = np.full(2, net), 9.81 * q * net * o["verim"] / 1000
    else:
        q, mw, dusu, alt = _makine_egrisi(o, debi, cap, g["santral"]["verim"], makine)
    en_cok = float(mw.max())
    iletim, hat = g["santral"].get("iletim_kaybi_orani") or 0.0, g.get("hat") or {}
    if not iletim and hat.get("kv") and hat.get("km"):
        iletim = min(0.5, hat_kaybi(en_cok, hat["km"], hat["kv"]))
    if not makine:
        mw = mw * (1 - iletim)
    elif farkli:
        egri = _farkli_egri(o, debi, cap, makine, iletim, bakimda)
        if egri is None:
            return None
        q, mw, dusu, alt = egri
    elif iletim or acik_unite:  # motor verim tavanını iletim kaybından sonra uygular
        q, mw, dusu, alt = _makine_egrisi(
            o, debi, cap, g["santral"]["verim"], makine, iletim, acik_unite
        )
    return _Guc(en_cok, net, o["brut"], q, mw, dusu, alt if makine else None)


def _makine_egrisi(o, debi, cap, verim, makine, iletim=0.0, acik_unite=None):
    """Her debide en iyi ünite sayısıyla güç. Göl suyu biriktirdiği için iki çalışma noktası arasında
    dönüşümlü çalışılabilir; bu yüzden noktaların üst (içbükey) zarfı alınır. Son değer alt zarftır:
    aynı su en az kaç MW ile geçirilebilir."""
    boru = _boru(o, debi, cap)
    santral = Santral(
        net_dusu_m=o["brut"],
        verim=verim,
        turbin_maks_m3s=debi,
        makine={**makine, **boru},
        iletim_kaybi_orani=iletim,
    )
    m = santral.makine
    acik = acik_unite or m.unite_sayisi
    noktalar, dipler = [(0.0, 0.0)], [(0.0, 0.0)]
    for x in np.linspace(0, acik / m.unite_sayisi, EGRI_NOKTASI + 1)[1:]:
        q = float(x * debi)
        guc = [
            santral_gucu_mw(santral, q, n)
            for n in range(1, acik + 1)
            if m.en_az_debi_orani - 1e-9 <= x * m.unite_sayisi / n <= 1 + 1e-9
        ]
        if guc:
            kuyruk = _kuyruk_yukselmesi(o, q)
            hq = o["brut"] - _boru_kaybi(o, q, cap)
            noktalar.append((q, max(guc) * (hq - kuyruk) / hq))
            dipler.append((q, -min(guc) * (hq - kuyruk) / hq))
    return _egri_noktalari(o, cap, noktalar, dipler)


def _boru(o, debi, cap) -> dict:
    if cap and o["boy"]:
        # Bütün su yolu o'dan gelir: modelde yazılı eski boru adedi veya tünel eğriye karışmasın
        boru = {"boru_capi_m": cap, "boru_boyu_m": o["boy"], "boru_kaybi_m": 0.0}
        boru |= dict(zip(("isale_capi_m", "isale_boyu_m"), o["isale"], strict=True))
        boru |= {"boru_adedi": o["adet"], "isale_puruzlulugu_mm": o["isale_puruz"]}
    else:
        kayip = _boru_kaybi(o, debi, cap)
        boru = {"boru_capi_m": None, "boru_boyu_m": None, "boru_kaybi_m": kayip}
        boru |= {"isale_capi_m": None, "isale_boyu_m": None}  # tünel kaybı yukarıdakinin içinde
    return boru | {"dere": None, "rampa_m3s_saat": None}  # eş ünitede kuyruksuyu ayrıca düşülür


def _farkli_egri(o, debi, cap, makine, iletim, bakimda=None):
    """Farklı ünitelerde her debide en iyi birlikte çalışma ve paylaşım (0033). `debi` ünitelerin
    toplamından farklıysa hepsi aynı oranda büyütülür. `iletim` None ise jeneratör çıkışı alınır."""
    uniteler = olceklenmis(uniteleri_denetle(makine["uniteler"]), debi)
    uniteler = tuple(
        replace(
            u,
            durum="bakim" if u.kimlik == bakimda else "hazir",
            baslangicta_calisiyor=False,
            iletim_kaybi_orani=None if iletim is None else u.iletim_kaybi_orani,
        )
        for u in uniteler
    )
    # Verim, düşü sınırı ve etiket net düşüye bakar; kuyruksuyu bu yüzden eğri çizilirken düşülür
    dere = o["dere"] and Dere(
        **{k: o["dere"][k] for k in ("genislik_m", "egim", "manning")}, ortalama_m3s=o["ort_akis"]
    )
    santral = Santral(
        net_dusu_m=o["brut"],
        verim=ortalama_verim(uniteler),
        turbin_maks_m3s=toplam_debi_m3s(uniteler),
        makine={**makine, "uniteler": uniteler, **_boru(o, debi, cap), "dere": dere},
        iletim_kaybi_orani=iletim or 0.0,
    )

    def noktalari(isaret, egriler):
        en_iyi = {0.0: 0.0}
        for _, debiler, gucler in egriler:
            for q, p in zip(debiler, gucler, strict=True):
                q = round(float(q), 9)
                en_iyi[q] = max(isaret * float(p), en_iyi.get(q, -math.inf))
        return sorted(en_iyi.items())

    egriler = guc_egrileri(santral, nokta=EGRI_NOKTASI + 1)
    if not egriler:
        if bakimda is None:
            raise SenaryoHatasi("Bu düşüde hiçbir ünite çalışamıyor. Düşü sınırlarını denetleyin")
        return None
    dip = egriler + guc_egrileri(santral, en_az_guc=True, nokta=EGRI_NOKTASI + 1)
    return _egri_noktalari(o, cap, noktalari(1, egriler), noktalari(-1, dip))


def _egri_noktalari(o, cap, noktalar, dipler):
    q, p = np.array(_zarf(noktalar)).T
    q, p = _seyrelt(q, p, p.max())
    q_alt, p_alt = _seyrelt(*np.array(_zarf(dipler)).T, p.max())
    net = [o["brut"] - _kayip(o, float(x), cap) for x in q[1:]]
    # İlk noktanın altında o noktada aralıklı çalışılır
    return q, p, np.array([net[0], *net]), (q_alt, -p_alt)


def _zarf(noktalar) -> list[tuple[float, float]]:
    zarf = []
    for q, p in noktalar:
        while len(zarf) > 1:
            (q0, p0), (q1, p1) = zarf[-2:]
            if (p1 - p0) * (q - q1) > (p - p1) * (q1 - q0):
                break
            zarf.pop()
        zarf.append((q, p))
    return zarf


def _seyrelt(q, p, olcek):
    """Yıllık plan küçük kalsın diye, eğriden en çok EGRI_HATASI x olcek ayrılan az sayıda nokta."""
    secilen = [0, len(q) - 1]
    while True:
        hata = p - np.interp(q, q[secilen], p[secilen])
        if hata.max() <= EGRI_HATASI * olcek:
            return q[secilen], p[secilen]
        secilen = sorted([*secilen, int(np.argmax(hata))])


def _guc_veya_hata(o: dict, g: dict) -> _Guc:
    egri = _guc(o, o["debi"], o["cap"], g)
    if egri is None:
        raise SenaryoHatasi("Boru kaybı düşüye göre çok büyük. Boru çapını büyütün")
    return egri


def _oran(g: dict) -> float:
    oran = g.get("gerceklesme_orani", 0.85)
    if not 0 < oran <= 1:
        raise SenaryoHatasi("Gelir gerçekleşme oranı 0 ile 1 arasında olmalı")
    return oran


@contextmanager
def _yil_adi(kat: float):
    """Savak yetmezse hatanın hangi akışta çıktığını söyler."""
    try:
        yield
    except SavakYetmez as hata:
        if kat == 1:
            raise
        raise SavakYetmez(f"Akış {kat:.2g} katına çıkınca: {hata}") from None


def yil_uretimi(g: dict, kat: float) -> tuple[float, float]:
    """Akışı kat kadar olan yılın enerjisi (MWh) ve eline geçen geliri (TL). Can suyu değişmez."""
    o = _oku(g)
    akis, can, yil_f, _ = _girdi(g)
    egri = _guc_veya_hata(o, g)
    q, kayip = akis * kat, o["brut"] - egri.net
    can = np.minimum(q, can)
    with _yil_adi(kat):
        plan = _yil_plani(
            o["debi"],
            g["rezervuar"],
            q,
            can,
            yil_f,
            g.get("dusu_egrisi"),
            kayip,
            egri,
            g["santral"],
        )
    enerji, gelir = _aylik(plan, egri.uret(plan))
    return float(enerji.sum()), float(gelir.sum()) * _oran(g)


def proje(g: dict, sonuc: dict) -> Proje:
    """Fizibilite sonucunun nakit akışı girdisi."""
    return _ekonomi(
        g, sonuc["yatirim_tl"], sonuc["enerji_mwh"], sonuc["gelir_tl"], sonuc["isletme_tl_yil"]
    )


def fizibilite(g: dict) -> dict:
    """Yıllık üretim, gelir, maliyet, NPV ve bunların akış, fiyat, maliyet belirsizliğine tepkisi."""
    o, kur, oran = _oku(g), _kur(g), _oran(g)
    akis, can, yil_f, kaynak = _girdi(g)
    egri = _guc_veya_hata(o, g)
    net, mw = egri.net, egri.mw
    kayip, dusu = o["brut"] - net, g.get("dusu_egrisi")

    def planla_yil(kat=1.0):
        q = akis * kat
        with _yil_adi(kat):
            plan = _yil_plani(
                o["debi"],
                g["rezervuar"],
                q,
                np.minimum(q, can),
                yil_f,
                dusu,
                kayip,
                egri,
                g["santral"],
            )
        guc = egri.uret(plan)
        return plan, guc, *_aylik(plan, guc)

    yillar = _yillar(g)
    planlar, sigmayan = {1.0: planla_yil()}, []

    def yil(kat):
        if kat not in planlar:
            try:
                planlar[kat] = planla_yil(kat)
            except SavakYetmez:
                # Yalnız duyarlılıkta denenen çok sulu yıl: üretim en sulu hesaplanan yılınki sayılır
                en_sulu = max(k for k, _ in yillar)
                if len(yillar) == 1 or kat <= en_sulu:
                    raise
                sigmayan.append(kat)
                planlar[kat] = yil(en_sulu)
        return planlar[kat]

    y = yil(1.0)[0]  # göl ve suyun değeri normal yıldan gösterilir

    def ortala(deger, x_akis=1.0):
        return sum(pay * deger(*yil(kat * x_akis)) for kat, pay in yillar)

    enerji, ham_gelir = ortala(lambda p, w, e, t: e), ortala(lambda p, w, e, t: t)
    guc = ortala(lambda p, w, e, t: w)
    savak, hacim = ortala(lambda p, *_: p["savak_hm3"]), ortala(lambda p, *_: p["hacim"])
    kalemler = maliyet(g, o, o["debi"], o["cap"], mw)
    birim = birim_maliyet(g, o, mw)
    yatirim = sum(x for _, x in kalemler) * kur
    if g.get("yatirim_tl") is not None:  # teklif veya keşif varsa o kullanılır
        yatirim = g["yatirim_tl"]
    isletme = yatirim * birim["isletme_orani"]
    gelir = ham_gelir * oran
    proje = _ekonomi(g, yatirim, float(enerji.sum()), float(gelir.sum()), isletme)
    e = degerlendir(proje)

    def npv(x_enerji=1.0, x_gelir=1.0, x_yatirim=1.0):
        p = _ekonomi(
            g,
            yatirim * x_yatirim,
            float(enerji.sum()) * x_enerji,
            float(gelir.sum()) * x_gelir,
            isletme * x_yatirim,
        )
        return degerlendir(p).npv_tl

    def akisla(kat):
        """Bütün yılların akışı kat kadar olunca ortalama enerji ve gelirin oranı."""
        e_kat, g_kat = (ortala(lambda *x, i=i: x[i].sum(), kat) for i in (2, 3))
        return e_kat / enerji.sum(), g_kat / ham_gelir.sum()

    tornado = [
        ("Fiyat, %20", npv(x_gelir=0.8), npv(x_gelir=1.2)),
        ("Yatırım, %30", npv(x_yatirim=1.3), npv(x_yatirim=0.7)),
    ]
    if ham_gelir.sum() > 0:
        tornado.insert(0, ("Akış, %40", npv(*akisla(0.6)), npv(*akisla(1.4))))
    sirali = np.sort(np.asarray(g.get("sureklilik_m3s") or akis))[::-1]
    sureklilik = np.interp(np.linspace(0, 1, 101), np.linspace(0, 1, len(sirali)), sirali)
    gelen = float(akis.sum() * 0.0864)
    return {
        "guc_mw": mw,
        "net_dusu_m": net,
        "boru_kaybi_m": _boru_kaybi(o, o["debi"], o["cap"]),
        "kuyruk_yukselmesi_m": _kuyruk_yukselmesi(o, o["debi"]),
        "enerji_mwh": float(enerji.sum()),
        "gelir_tl": float(gelir.sum()),
        "kapasite_faktoru": float(enerji.sum()) / (mw * 8760),
        "ortalama_satis_tl_mwh": float(gelir.sum() / enerji.sum()) if enerji.sum() > 0 else None,
        "ortalama_fiyat_tl_mwh": float(yil_f.mean()),
        "fiyat_kaynagi": kaynak,
        "savak_orani": float(savak.sum()) / gelen if gelen > 0 else 0.0,
        "calisma_saati": ortala(lambda p, *_: p["saat"]),
        "yillar": yillar,
        # Akış duyarlılığında savağın geçiremediği yılın akış katı; o yılın üretimi vekildir
        "savak_yetmeyen_kat": min(sigmayan, default=None),
        "aylik": {
            "enerji_mwh": enerji.tolist(),
            "gelir_tl": gelir.tolist(),
            "savak_hm3": savak.tolist(),
            "gelen_hm3": (np.bincount(AY, akis, 12) * 0.0864).tolist(),
            "hacim_hm3": hacim.tolist(),
        },
        "hacim_gun": y["hacim_gun"].tolist(),
        "saatlik_guc_mw": _saat_dagilimi(guc, 24 // ADIM_SAAT).tolist(),
        "seviye_kazanci": 1 - y["sabit_oran"],
        "esik_tl_mwh": y["esik_tl_mwh"].tolist(),
        "saatlik_fiyat": yil_f.mean(axis=0).tolist(),
        "sureklilik_m3s": sureklilik.tolist(),
        "guvenilir_debi_m3s": float(sureklilik[95]),
        "maliyet": [[a, x * kur] for a, x in kalemler],
        "birim": birim,
        "yatirim_tl": yatirim,
        "yatirim_usd_kw": yatirim / kur / (mw * 1000),
        "isletme_tl_yil": isletme,
        "ekonomi": asdict(e) | {"net_tl": [x.net_tl for x in e.yillar]},
        "tornado": tornado,
        "karlilik": karlilik(proje),
    }


def tasarim(g: dict) -> dict:
    """Boru çapı, türbin debisi ve (kot-hacim eğrisi varsa) baraj yüksekliği için NPV taraması.

    Tarama yaklaşıktır: her türbin debisinde su planı tek çapla çözülür, öteki çaplar aynı planla
    değerlendirilir. Bu plan her çapta uygulanabilir olduğundan bulunan NPV gerçeğinden yüksek olamaz.
    Kurak ve sulu yılın etkisi taramada sabit düşüyle yaklaşık bulunur (0040).
    Sonra en iyi TAM_ADAY aday kendi eğrisiyle yeniden çözülür (`tam`)."""
    o, kur, oran = _oku(g), _kur(g), _oran(g)
    akis, can, yil_f, _ = _girdi(g)
    isletme_orani = birim_maliyet(g, o, 1.0)["isletme_orani"]
    yillar = _yillar(g)

    def planla(debi, egri, kayip, rez, egri_dusu, tam=False):
        """Normal yılın planı ve öbür yılların etkisi. Taramada bu etki sabit düşüyle bulunur."""

        def plan(kat, h):
            q = akis * kat
            can_kat = np.minimum(q, can)
            with _yil_adi(kat):
                return _yil_plani(debi, rez, q, can_kat, yil_f, h, kayip, egri, g["santral"])

        normal = plan(1.0, egri_dusu)

        def uretim(kat):
            h = egri_dusu if tam else None
            p = normal if kat == 1 and h is egri_dusu else plan(kat, h)
            return [float(x.sum()) for x in _aylik(p, egri.uret(p))]

        carpan = _yil_carpani(yillar, uretim)
        iptal.ilerle()
        return normal | {"carpan": carpan}

    def npv(debi, cap, plan, o2, g2):
        egri = _guc(o2, debi, cap, g2)
        if egri is None:
            return None
        mw = egri.mw
        yatirim = sum(x for _, x in maliyet(g2, o2, debi, cap, mw)) * kur
        aylik = _aylik(plan, egri.uret(plan))
        enerji, gelir = (float(x.sum()) * c for x, c in zip(aylik, plan["carpan"], strict=True))
        gelir *= oran
        if enerji <= 0:
            return None
        e = degerlendir(_ekonomi(g2, yatirim, enerji, gelir, yatirim * isletme_orani))
        return {
            "debi_m3s": debi,
            "cap_m": cap,
            "hiz_m_s": 4 * debi / o2["adet"] / math.pi / cap**2 if cap else None,
            "boru_adedi": o2["adet"],
            "unite_sayisi": (g2["santral"].get("makine") or {}).get("unite_sayisi"),
            "guc_mw": mw,
            "enerji_mwh": enerji,
            "yatirim_tl": yatirim,
            "npv_tl": e.npv_tl,
            "irr": e.irr,
            "tam": False,
        }

    ort = float(akis.mean())
    if g.get("yer"):  # yalnız yere göre öneri: yükseklik ve güç birlikte
        debiler = sorted({_yuvarla(ort * x) for x in (0.7, 1, 1.6, 2.5)})
        iptal.basla(len(debiler) * (5 if (g.get("baraj") or {}).get("egri") else 7))
        return {"yer": _yer_tara(g, o, planla, npv, debiler), "ortalama_m3s": ort}
    debiler = {_yuvarla(ort * x) for x in (0.5, 0.75, 1, 1.5, 2, 2.5, 3, 4)}
    debiler = sorted({d for d in debiler if abs(d / o["debi"] - 1) > 0.05} | {o["debi"]})
    # Kayıp her debide şimdiki boruda olduğu kadar alınır; güç sonra gerçek çapla hesaplanır
    kayip, dusu = _kayip(o, o["debi"], o["cap"]), g.get("dusu_egrisi")
    planlar = {}
    kesin_yil = len(yillar) > 1  # kurak ve sulu yıl da adayın kendi eğrisi ve düşüsüyle çözülür
    iptal.basla(
        len(debiler) + TAM_ADAY + kesin_yil + 3 + 8 * bool((g.get("baraj") or {}).get("egri"))
    )
    for d in debiler:
        # Borudaki hız değişmesin diye çap debinin kareköküyle büyür
        cap = o["cap"] and o["cap"] * math.sqrt(d / o["debi"])
        e = _guc(o, d, cap, g) or _guc(o, d, math.sqrt(4 * d / o["adet"] / math.pi / 1.5), g)
        if e is None:
            continue
        try:
            planlar[d] = planla(d, e, kayip, g["rezervuar"], dusu)
        except SavakYetmez:
            if d == o["debi"]:
                raise
    noktalar = []
    for d, tarama in planlar.items():
        if o["boy"]:  # hız yaklaşık 1,5 ile 7 m/s arası
            caplar = {
                round(math.sqrt(4 * d / o["adet"] / math.pi / v), 1) or 0.1
                for v in (7, 6, 5, 4, 3, 2, 1.5)
            }
            if d == o["debi"] and o["cap"]:
                caplar |= {o["cap"]} | {
                    round(o["cap"] * x, 2) for x in (0.6, 0.7, 0.8, 0.9, 1.1, 1.2, 1.35, 1.5)
                }
            caplar = {c for c in caplar | {sinir_capi(o, d)} if c and sinira_uyar(o, d, c)}
        else:
            caplar = {None} if sinira_uyar(o, d, None) else set()
        noktalar += [
            n for c in sorted(caplar, key=lambda x: x or 0) if (n := npv(d, c, tarama, o, g))
        ]
    if not noktalar:
        if planlar and not any(tunel_uyar(o, d) for d in planlar):
            raise YolSigmaz(
                f"Yazılan tünel dar: denenen her debide hız {EN_COK_TUNEL_HIZI_M_S:g} m/s'yi veya "
                f"kayıp düşünün %{100 * EN_COK_KAYIP:g} sınırını aşıyor. "
                "Tünel çapını büyütün veya boru önerisini yeniden çalıştırın"
            )
        raise SenaryoHatasi(
            "Denenen hiçbir boyutta üretim çıkmadı veya boru hız ve kayıp sınırına uymadı. "
            "Boru sayısını, boyunu ve düşüyü denetleyin"
        )

    def tam_coz(d, c):
        plan = planla(d, _guc(o, d, c, g), _kayip(o, d, c), g["rezervuar"], dusu, tam=True)
        return npv(d, c, plan, o, g) | {"tam": True}

    adaylar = sorted(range(len(noktalar)), key=lambda i: -noktalar[i]["npv_tl"])[:TAM_ADAY]
    for i in adaylar:
        n = tam_coz(noktalar[i]["debi_m3s"], noktalar[i]["cap_m"])
        # Değişken düşüde çözüm yereldir; aynı yıllarda taramanın planı daha iyi çıkarsa o kalır
        if not kesin_yil and noktalar[i]["npv_tl"] > n["npv_tl"]:
            n = noktalar[i] | {"tam": True}
        noktalar[i] = n
    simdiki = None
    if o["debi"] in planlar:  # tarama planı zaten bu çapla çözüldü
        simdiki = npv(o["debi"], o["cap"], planlar[o["debi"]], o, g)
        if simdiki and kesin_yil:
            simdiki = tam_coz(o["debi"], o["cap"])
            for i, n in enumerate(noktalar):  # şimdiki boyut da kesin kıyasa girer
                if (n["debi_m3s"], n["cap_m"]) == (o["debi"], o["cap"]):
                    noktalar[i] = simdiki
    en_iyi = max((n for n in noktalar if n["tam"]), key=lambda n: n["npv_tl"])
    uniteler = _unite_tara(g, o, en_iyi, planla, npv, dusu)
    en_iyi = max([en_iyi, *uniteler], key=lambda n: n["npv_tl"])
    return {
        "noktalar": noktalar,
        "en_iyi": en_iyi,
        "uniteler": uniteler,
        "yapma": en_iyi["npv_tl"] <= 0,  # yapmamanın NPV'si sıfırdır
        "simdiki": simdiki,
        # Şimdiki su yolu sınırları aşıyorsa yalnız kıyas içindir, öneri olamaz
        "simdiki_uyar": sinira_uyar(o, o["debi"], o["cap"]),
        "yukseklik": _yukseklik_tara(g, o, planla, npv),
    }


def _unite_tara(g, o, n, planla, npv, dusu) -> list[dict]:
    """Bulunan debi ve çapta 1-4 eş ünite: az ünite ucuzdur, çok ünite az suda verimli çalışır."""
    makine = g["santral"].get("makine")
    if not makine or makine.get("uniteler"):
        return []
    simdiki, sonuc = makine.get("unite_sayisi") or 1, [n]
    for adet in {1, 2, 3, 4} - {simdiki}:
        m = {**makine, "unite_sayisi": adet, "bastaki_unite": 0}
        g2 = g | {"santral": {**g["santral"], "makine": m}}
        egri = _guc(o, n["debi_m3s"], n["cap_m"], g2)
        if egri is None:
            continue
        kayip = _kayip(o, n["debi_m3s"], n["cap_m"])
        plan = planla(n["debi_m3s"], egri, kayip, g["rezervuar"], dusu, tam=True)
        if x := npv(n["debi_m3s"], n["cap_m"], plan, o, g2):
            sonuc.append(x | {"tam": True})
    return sorted(sonuc, key=lambda x: x["unite_sayisi"] or 0)


def debi_onerisi(g: dict) -> dict:
    """Yeni santralin türbin debisi: doğal akış aynı kalırken en yüksek NPV'yi veren debi.

    Hızlı tarama: düşü sabit, normal yıl. Boru her debide kendi ekonomik çapındadır. Hiçbir debi kâra
    geçmiyorsa `debi_m3s` None olur; en az zararlısı öneri diye verilmez. Suyu geçirilemeyen veya borusu
    sınırlara uymayan debiler `olanaksiz` listesindedir; hepsi öyleyse hata verilir."""
    from hesplan.su_yolu_onerisi import oner

    o, kur, oran = _oku(g), _kur(g), _oran(g)
    akis, can, yil_f, kaynak = _girdi(g)
    ort, noktalar, olanaksiz = float(akis.mean()), [], []
    if ort <= 0:
        raise SenaryoHatasi("Akarsuda su yok")
    iptal.basla(len(DEBI_KATLARI))
    for kat in DEBI_KATLARI:
        debi = _yuvarla(ort * kat)
        makine = g["santral"].get("makine")
        g2 = g | {"santral": {**g["santral"], "turbin_maks_m3s": debi}}
        try:  # yalnız bu debinin olanaksızlığı geçilir; geçersiz girdi ve durdurma yukarı çıkar
            if makine and o["boy"]:
                m = {**makine, **oner(g2)["secilen"]["makine"]}
                g2["santral"]["makine"] = m
            o2 = _oku(g2)
            egri = _guc(o2, debi, o2["cap"], g2)
            if egri is None:
                raise YolSigmaz("Boru kaybı düşüye göre çok büyük")
            kayip = o2["brut"] - egri.net
            plan = _yil_plani(
                debi, g["rezervuar"], akis, can, yil_f, None, kayip, egri, g2["santral"]
            )
        except (SavakYetmez, YolSigmaz) as e:
            olanaksiz.append({"kat": kat, "debi_m3s": debi, "neden": str(e)})
            continue
        finally:
            iptal.ilerle()
        enerji, gelir = (float(x.sum()) for x in _aylik(plan, egri.uret(plan)))
        yatirim = sum(x for _, x in maliyet(g2, o2, debi, o2["cap"], egri.mw)) * kur
        isletme = yatirim * birim_maliyet(g2, o2, egri.mw)["isletme_orani"]
        npv = degerlendir(_ekonomi(g2, yatirim, enerji, gelir * oran, isletme)).npv_tl
        noktalar.append(
            {
                "kat": kat,
                "debi_m3s": debi,
                "guc_mw": egri.mw,
                "enerji_mwh": enerji,
                "yatirim_tl": yatirim,
                "npv_tl": npv,
            }
        )
    if not noktalar:
        raise SenaryoHatasi(f"Denenen hiçbir türbin debisi mümkün değil. {olanaksiz[-1]['neden']}")
    en = max(noktalar, key=lambda n: n["npv_tl"])
    return {
        "debi_m3s": en["debi_m3s"] if en["npv_tl"] > 0 else None,
        "kat": en["kat"],
        "noktalar": noktalar,
        "olanaksiz": olanaksiz,
        "ortalama_akis_m3s": ort,
        "ortalama_fiyat_tl_mwh": float(yil_f.mean()),
        "fiyat_kaynagi": kaynak,
    }


def boru_egrisi(g: dict) -> list[dict]:
    """Boru çapına göre tam debideki kayıp, hız ve çelik ağırlığı."""
    o = _oku(g)
    if not o["boy"]:
        raise SenaryoHatasi("Boru boyunu yazın")
    sonuc = []
    for i in range(25):
        hiz = 9 * (1.2 / 9) ** (i / 24)  # 9 ile 1,2 m/s arası
        cap = math.sqrt(4 * o["debi"] / o["adet"] / math.pi / hiz)
        sonuc.append(
            {
                "cap_m": cap,
                "hiz_m_s": hiz,
                "kayip_m": _boru_kaybi(o, o["debi"], cap),
                "agirlik_t": o["adet"] * boru_agirligi_kg(cap, o["boy"], o["brut"]) / 1000,
            }
        )
    return sonuc


def su_yolu_incele(g: dict) -> dict:
    """Modeldeki borunun akış, kayıp ve su darbesi sonuçları. `darbe`: ekrandaki ek girdiler."""
    o, ek = _oku(g), g.get("darbe") or {}
    if not o["boy"] or not o["cap"]:
        raise SenaryoHatasi("Boru çapını ve boyunu yazın")
    kalinlik = ek.get("kalinlik_mm") or 1000 * et_kalinligi_m(o["cap"], o["brut"])
    girdi = {
        "debi_m3s": o["debi"] / o["adet"],  # bir borunun; tünelin önünde denge bacası varsayılır
        "brut_m": o["brut"],
        "cap_m": o["cap"],
        "boy_m": o["boy"],
        "puruzluluk_mm": o["puruz"],
        "yerel_k": o["yerel_k"],
        "sicaklik_c": o["sicaklik"],
        "kalinlik_mm": kalinlik,
    }
    ek = {k: v for k, v in ek.items() if v is not None and k in ("kapanma_s", "agiz_derinligi_m")}
    return su_yolu.incele(girdi | ek) | {
        "kalinlik_mm": kalinlik,
        "boru_adedi": o["adet"],
        "tunel_kaybi_m": _isale_kaybi(o, o["debi"]),
    }


def _yukseklik_tara(g, o, planla, npv, debi=None, cap=None, paylar=None, tipler=None) -> list[dict]:
    """Baraj alçaldıkça düşü, hacim ve gövde birlikte küçülür. Haritadaki eğrinin üstüne çıkılmaz.
    Düşü azalınca aynı kayıp büyük kalır: boru, o düşünün sınırına uyacak kadar genişletilir; olmuyorsa
    o yükseklik atlanır."""
    baraj = g.get("baraj") or {}
    egri, h = baraj.get("egri"), baraj.get("yukseklik_m")
    if not egri or not h or not baraj.get("tepe_boyu_m"):
        return []
    dere = baraj.get("dere_kotu_m", egri[-1][0] - h)
    if debi is None:
        debi, cap = o["debi"], o["cap"]
    kot, hacim = [dere] + [n[0] for n in egri], [0.0] + [n[1] for n in egri]
    oran = baraj.get("en_az_oran", 0.6)

    def orta_kot(yuk):
        ust, alt = np.interp(dere + yuk, kot, hacim), np.interp(dere + yuk * oran, kot, hacim)
        return float(np.interp((ust + alt) / 2, hacim, kot)), float(alt), float(ust)

    simdiki, sonuc = orta_kot(h)[0], []

    def dusu(alt, ust):
        if g.get("dusu_egrisi") is None:
            return None
        v = np.linspace(alt, ust, 31)
        return np.c_[v, o["brut"] - simdiki + np.interp(v, hacim, kot)].tolist()

    for pay in paylar or (0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0):
        orta, alt, ust = orta_kot(h * pay)
        brut = o["brut"] - (simdiki - orta)
        if brut <= 1 or ust <= alt:
            continue
        rez = {"min_hm3": alt, "maks_hm3": ust}
        g2 = g | {
            "rezervuar": rez,
            # V vadi kabulü: tepe boyu yükseklikle orantılı kısalır
            "baraj": baraj | {"yukseklik_m": h * pay, "tepe_boyu_m": baraj["tepe_boyu_m"] * pay},
        }
        o2 = o | {"brut": brut}
        c = cap
        if not sinira_uyar(o2, debi, c):
            c = sinir_capi(o2, debi) if c and o["boy"] else None
            if c is None:
                continue
        e = _guc(o2, debi, c, g2)
        if e is None:
            continue
        try:
            plan = planla(debi, e, _kayip(o2, debi, c), rez, dusu(alt, ust))
        except SavakYetmez:
            continue
        denenen = []
        for tip in tipler or (baraj.get("tip"),):
            n = npv(debi, c, plan, o2, g2 | {"baraj": g2["baraj"] | {"tip": tip}})
            if n:
                denenen.append(n | {"tip": tip})
        if denenen:
            n = max(denenen, key=lambda x: x["npv_tl"])
            sonuc.append(n | {"yukseklik_m": h * pay, "hacim_hm3": ust, "aktif_hm3": ust - alt})
    return sonuc


def _yer_tara(g, o, planla, npv, debiler) -> list[dict]:
    """Her baraj yüksekliği için en iyi güç ve gövde tipi. Arazi eğrisi yoksa V vadi kabulü."""
    baraj = g.get("baraj") or {}
    h = baraj.get("yukseklik_m")
    if not h or not baraj.get("tepe_boyu_m"):
        raise SenaryoHatasi("Yere göre öneri için baraj yüksekliği ve tepe boyu gerekli")
    paylar = (0.4, 0.55, 0.7, 0.85, 1.0)
    if not baraj.get("egri"):
        paylar += (1.2, 1.4)
        ust = g["rezervuar"]["maks_hm3"]
        z = np.linspace(0, 1.4, 57)[1:]
        baraj = baraj | {"egri": [[h * x, ust * x**2.5] for x in z.tolist()], "dere_kotu_m": 0.0}
    en_iyi = {}
    for debi in debiler:
        # Borudaki hız değişmesin diye çap debinin kareköküyle büyür
        cap = o["cap"] and math.ceil(100 * o["cap"] * math.sqrt(debi / o["debi"]) - 1e-6) / 100
        for x in _yukseklik_tara(
            g | {"baraj": baraj}, o, planla, npv, debi, cap, paylar, ("beton", "dolgu")
        ):
            onceki = en_iyi.get(x["yukseklik_m"])
            if onceki is None or x["npv_tl"] > onceki["npv_tl"]:
                en_iyi[x["yukseklik_m"]] = x
    if not en_iyi:
        raise SenaryoHatasi("Bu yerde denenen hiçbir yükseklikte üretim çıkmadı")
    return [en_iyi[k] for k in sorted(en_iyi)]


def _yuvarla(x: float) -> float:
    return float(f"{x:.3g}")
