"""Gün içi plan: şu andan yarının sonuna kadar hangi saatte kaç ünite, hangi yükte.

Yeni akış veya fiyat gelince plan kalan saatler için yeniden çözülür. `deneme`, bunun sabit plana göre
ne kazandırdığını uydurma günlerde ölçer. Kurallar: docs/kararlar/0016-gun-ici-plan.md
"""

import math
import time
from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta
from itertools import pairwise, product

import numpy as np

from hesplan import fiyat, isletme
from hesplan.degisken_dusu import _yuvarla
from hesplan.denetim import SenaryoHatasi, _sayi
from hesplan.fizibilite import ay_serisi
from hesplan.kaskat import Kaskat
from hesplan.makine import Makine, dusu_ve_verim, santral_gucu_mw
from hesplan.senaryo import HM3_CARPANI, Rezervuar, Santral, Senaryo
from hesplan.unite import _Durum, en_iyi_plan
from hesplan.uniteler import (
    calisma_durumlari,
    durum_uniteleri,
    gruplar,
    net_dusu,
    paylasimi_yenile,
    paylastir,
    unite_gucleri_mw,
    uygun_debi,
)

UFUK = 48  # saat: bugün ve yarın
PTF_SAATI = 14  # yarının PTF'si bu saatte açıklanır
AKIS_HAFIZASI = 24.0  # saat: ölçülen akışın tahminden farkı bu sürede kaybolur
FIYAT_HAFIZASI = 6.0
COZUCU = {"mip_rel_gap": 1e-3, "time_limit": 3}
HIZLI = {"mip_rel_gap": 2e-3, "time_limit": 1}  # denemede gün başına yirmiye yakın plan çözülür
EGRI_HATASI = 0.01  # kaba eğri parçaları çözümü hızlandırır; gelir gerçek eğriyle hesaplanır
EN_COK_GUN = 20
BUTCE_S = 60  # zor çözülen santralde bu süreden sonra yeni gün denenmez
GIP_KAPANIS = 2  # teslimattan 60 dk önce kapanır: şu anki saatin içinden iki saat sonrası açıktır
DENGESIZLIK = 0.06  # EPDK 2026, sistem açığındaki eksik üretim; kapanmış saatte temkinli bedel
DEGISTI = 0.02  # akış, planın kullandığı tahminden bu kadar saparsa plan yenilenir


@dataclass(frozen=True)
class _Tesis:
    santral: Santral
    rez: Rezervuar
    hedef_hm3: float  # ufuk sonunda istenen hacim
    sapma: float | np.ndarray  # ufkun her saati için ayrı da olabilir

    @property
    def birim(self) -> float:
        return self.santral.turbin_maks_m3s / self.santral.makine.unite_sayisi

    @property
    def uniteler(self):
        """Farklı üniteler; eş ünitede None. Çalışma kararı (`unite`) eş ünitede sayı, farklı
        ünitelerde her ünitenin çalışıp çalışmadığıdır."""
        return self.santral.makine.uniteler


@dataclass
class _Gidis:
    """Uygulanan saatlerin kaydı."""

    hacim: list[float]
    unite: list  # başta geçmiş saatler vardır; sayı veya (farklı ünitelerde) doğru-yanlış dizisi
    turbin: list[float]
    savak: list[float]
    guc: list[float]
    zorunlu: int = 0  # suyun yetmediği ve planın bozulduğu saat
    debiler: list = field(default_factory=list)  # farklı ünitelerde her ünitenin debisi, m3/s


def _yenile(t: _Tesis, hacim, gecmis, giris, can, fiyatlar, satilan, eski, onceki=None):
    """Yeni bilgiyle plan. Kısa sürede eskisinden iyisi bulunamazsa eski plan sürer. `onceki`: bir önceki
    saatte türbinden gerçekten geçen debi."""
    yeni = _planla(t, hacim, gecmis, giris, can, fiyatlar, satilan, HIZLI, 1, onceki)
    b = len(gecmis)

    def sira(plan):
        y = _yurut(t, hacim, gecmis, *plan, giris, can, fiyatlar)
        return -_hizli_degisim(t, y, b, onceki), _deger(t, y, b, fiyatlar, satilan)

    return max((yeni, eski), key=sira)


def _ustu(t: _Tesis, debi: float, u) -> float:
    """Çalışan ünitelerin en az debilerinin üstündeki su, m3/s."""
    return t.santral.makine.en_az_ustu(debi, t.santral.turbin_maks_m3s, u)


def _hizli_degisim(t: _Tesis, y: "_Gidis", b: int, onceki=None) -> int:
    """Debinin izin verilenden hızlı değiştiği saat sayısı. `b`: `y.unite` başındaki geçmiş saatler."""
    rampa = t.santral.makine.rampa_m3s_saat
    if not rampa:
        return 0
    ustu = [_ustu(t, q, u) for q, u in zip(y.turbin, y.unite[b:], strict=True)]
    if onceki is not None and b:
        ustu.insert(0, _ustu(t, onceki, y.unite[b - 1]))
    return sum(abs(x - z) > rampa + 1e-6 for z, x in pairwise(ustu))


def _planla(
    t: _Tesis, hacim, gecmis, giris, can, fiyatlar, satilan=None, ayar=COZUCU, tur=2, onceki=None
):
    """Kalan saatlerin en iyi planı: (türbin debisi, ünite sayısı).

    Düşü seviyeyle değişiyorsa ilk plan göl hep şimdiki seviyedeymiş gibi, sonraki turlar bir önceki
    planın seviyesiyle kurulur. Gerçek düşüyle en çok kazandıran plan seçilir."""
    n = len(fiyatlar)
    can = tuple(min(c, g) for c, g in zip(can, giris, strict=True))
    if t.rez.dusu_egrisi is None:
        return _coz(t, hacim, gecmis, giris, can, fiyatlar, satilan, ayar, None, onceki)
    # Başlangıç kabulü: gelen su ve hedefin üstündeki su saatlere eşit bölünür
    q0 = np.mean(np.subtract(giris, can)) + (hacim - t.hedef_hm3) / (n * HM3_CARPANI)
    yol = np.full(n, float(hacim)), np.full(n, min(max(0.0, q0), t.santral.turbin_maks_m3s))
    en_iyi, en_iyi_deger = None, -math.inf
    for _ in range(tur):
        plan = _coz(t, hacim, gecmis, giris, can, fiyatlar, satilan, ayar, yol, onceki)
        y = _yurut(t, hacim, gecmis, *plan, giris, can, fiyatlar)
        deger = _deger(t, y, len(gecmis), fiyatlar, satilan)
        if deger > en_iyi_deger:
            en_iyi, en_iyi_deger = plan, deger
        yol = (np.array(y.hacim[:-1]) + y.hacim[1:]) / 2, np.array(y.turbin)
    return en_iyi


def _coz(t: _Tesis, hacim, gecmis, giris, can, fiyatlar, satilan, ayar, yol, onceki=None):
    santral, tavan, plan_fiyati, ek = t.santral, None, None, {}
    if t.uniteler and yol is not None:  # güç eğrisi ve düşü sınırları göl seviyesinden
        dusu = _yuvarla(t.rez.dusu(hacim))
        _, plan_fiyati = _seviye_degerli_fiyat(t, dusu, *yol, fiyatlar)
        ek = {"plan_dusu_m": (dusu,), "plan_egrisi": (t.rez.dusu_egrisi,)}
    elif yol is not None:
        dusu = t.rez.dusu(hacim)
        santral = replace(santral, net_dusu_m=dusu)
        oran, plan_fiyati = _seviye_degerli_fiyat(t, dusu, *yol, fiyatlar)
        kisik = t.santral.net_dusu_m / (dusu * oran)  # jeneratör sınırı
        kisik = np.clip(kisik, t.santral.makine.en_az_debi_orani, 1.0)
        tavan = (tuple((t.santral.turbin_maks_m3s * kisik).tolist()),)
    v = hacim
    baypas = santral.can_suyu_yolu == "baypas"
    for g, c in zip(giris, can, strict=True):
        v = min(t.rez.maks_hm3, v + (g - c if baypas else g - max(g, c)) * HM3_CARPANI)
    en_cok = max(t.rez.min_hm3, v - 1e-9)
    if t.uniteler:
        sayilar = [[sum(h[i] for i in g) for h in gecmis] for g in gruplar(t.uniteler)]
        makine = santral.makine
        uniteler = [
            replace(u, baslangicta_calisiyor=bool(c))
            for u, c in zip(t.uniteler, gecmis[-1], strict=True)
        ]
        santral = replace(santral, makine=replace(makine, uniteler=uniteler))
    else:
        sayilar = [gecmis]
    durum = [
        [
            _Durum(
                int(x[-1]),
                tuple(np.maximum(0, np.diff(x)).tolist()),
                tuple(np.maximum(0, -np.diff(x)).tolist()),
            )
            for x in sayilar
        ]
    ]
    hedef = min(t.hedef_hm3, en_cok)
    # Ünite kuralları hedefi olanaksız kılarsa hedef adım adım gevşer. Su, önceki saatin debisinden
    # sürdürmeye yetmiyorsa yalnız ilk saatin değişim hızı serbest kalır.
    basta = [None]
    if onceki is not None and santral.makine.rampa_m3s_saat:
        basta.insert(0, (_ustu(t, onceki, gecmis[-1]),))
    for ustu, pay in product(basta, (1.0, 0.99, 0.97, 0.9, 0.75, 0.5, 0.0)):
        son = t.rez.min_hm3 + pay * (hedef - t.rez.min_hm3)
        rez = replace(t.rez, baslangic_hm3=hacim, son_min_hm3=son, dusu_egrisi=None)
        s = Senaryo(
            "gün içi",
            datetime(2026, 1, 1, tzinfo=fiyat.TR),
            1,
            santral,
            rez,
            tuple(giris),
            can,
            tuple(fiyatlar),
        )
        k = Kaskat(
            "gün içi",
            (s,),
            plan_fiyati=plan_fiyati,
            turbin_tavani_m3s=tavan,
            satilan_mw=None if satilan is None or len(satilan) == 0 else tuple(satilan),
            sapma_orani=t.sapma
            if np.ndim(t.sapma) == 0 or satilan is None
            else tuple(np.asarray(t.sapma)[: len(satilan)].tolist()),
            onceki_ustu_m3s=ustu,
            egri_hatasi=EGRI_HATASI,
            **ek,
        )
        try:
            plan = en_iyi_plan(k, durum, ayar)
        except RuntimeError:  # kısa sürede hiç plan bulunamadı
            plan = en_iyi_plan(k, durum, ayar | {"time_limit": 20})
        if plan is not None:
            unite = plan.unite[0]
            if t.uniteler:
                unite = [tuple(q > 0 for q in saat) for saat in unite]
            return np.maximum(0, plan.turbin_m3s[0]), unite
    raise SenaryoHatasi(
        "Bu durumdan plan kurulamıyor: su, çalışan ünitelerin en az çalışma süresine yetmiyor "
        "olabilir. Ünite sayısını, göl hacmini ve akışı denetleyin"
    )


def _seviye_degerli_fiyat(t: _Tesis, dusu: float, hacim, debi, fiyatlar):
    """Her saatin düşüsünün `dusu` değerine oranı ve plan fiyatı.

    Gölde bekleyen su sonraki saatlerin düşüsünü artırır; bunun değeri fiyattan düşülür. `hacim` ve
    `debi`, saatlerin beklenen hacmi ve türbin debisidir."""
    p = np.asarray(fiyatlar, float)
    v, h = np.array(t.rez.dusu_egrisi).T
    fark = 1e-3 * (v[-1] - v[0])
    ust, alt = np.minimum(hacim + fark, v[-1]), np.maximum(hacim - fark, v[0])
    egim = (np.interp(ust, v, h) - np.interp(alt, v, h)) / (ust - alt)  # m/hm3
    oran = np.interp(hacim, v, h) / dusu
    saatlik = p * debi * egim  # TL/hm3; 9,81 x verim / 1000 çarpanı aşağıda sadeleşir
    kalan = np.cumsum(saatlik[::-1])[::-1] - saatlik / 2
    sonuc = np.maximum(p * oran - kalan * HM3_CARPANI / dusu, np.where(p > 0, 0.05 * p, p))
    return oran, (tuple(sonuc.tolist()),)


def _uygula(t: _Tesis, y: _Gidis, q: float, u, giris: float, can: float, fiyat=0.0) -> None:
    """Planın bir saatini gerçek suyla yürütür. Su yetmezse yük, sonra ünite azaltılır; göl taşacaksa
    önce çalışan üniteler tam yüke çıkar, kalan su savaktan gider."""
    v0, rez = y.hacim[-1], t.rez
    baypas = t.santral.can_suyu_yolu == "baypas"
    can = min(can, giris)
    gelen = v0 + (giris - (can if baypas else 0.0)) * HM3_CARPANI
    q = min(q, max(0.0, (gelen - rez.min_hm3) / HM3_CARPANI))
    yeni_u, q = _suya_uydur(t, u, q)
    if yeni_u != u:
        u = yeni_u
        y.zorunlu += 1
    fazla = max(0.0, (gelen - rez.maks_hm3) / HM3_CARPANI - q)
    if fazla and _acik(u):
        ek = max(0.0, _en_cok_debi(t, u, q + fazla) - q)
        q, fazla = q + ek, fazla - ek
    savak = fazla if baypas else max(fazla, can - q)
    v = min(rez.maks_hm3, max(rez.min_hm3, gelen - (q + savak) * HM3_CARPANI))
    y.turbin.append(q)
    y.savak.append(savak)
    y.unite.append(u)
    y.hacim.append(v)
    dusu = rez.dusu((v0 + v) / 2)
    if t.uniteler:
        acik = tuple(i for i, c in enumerate(u) if c)
        brut = None if dusu is None else [dusu]
        (debiler,) = paylasimi_yenile(t.santral, [acik], [q], brut, [fiyat])
        y.debiler.append(debiler)
        y.guc.append(math.fsum(unite_gucleri_mw(t.santral, debiler, dusu)))
    else:
        y.guc.append(santral_gucu_mw(t.santral, q, u, dusu))


def _acik(u) -> int:
    """Çalışan ünite sayısı."""
    return int(u) if np.ndim(u) == 0 else sum(u)


def _en_cok_debi(t: _Tesis, u, istenen: float) -> float:
    """Çalışan ünitelerin geçirebileceği, `istenen`i aşmayan en büyük debi; yoksa 0."""
    if t.uniteler:
        return uygun_debi(t.santral, tuple(i for i, c in enumerate(u) if c), istenen) or 0.0
    return min(istenen, u * t.birim)


def _suya_uydur(t: _Tesis, u, q: float):
    """Su, çalışan ünitelerin en az debisine yetmiyorsa ünite azaltır: (çalışma, debi)."""
    if not t.uniteler:
        en_az = t.birim * t.santral.makine.en_az_debi_orani
        if u and q < u * en_az - 1e-9:
            u = int(q / en_az + 1e-9) if en_az > 0 else u
            q = q if u else 0.0
        return u, q
    if not any(u):
        return u, 0.0
    while any(u):
        acik = tuple(i for i, c in enumerate(u) if c)
        x = uygun_debi(t.santral, acik, q)
        if x is not None:
            return u, x

        # Durunca kalanların en çok güç verdiği ünite durur
        def kalan(i, u=u):
            v = tuple(c and k != i for k, c in enumerate(u))
            diger = tuple(k for k, c in enumerate(v) if c)
            x = uygun_debi(t.santral, diger, q) if diger else None
            en_az = sum(t.uniteler[k].debi_min_m3s for k in diger)
            guc = -math.inf if x is None else float(paylastir(t.santral, diger, [x])[1][0])
            return guc, -en_az, v

        u = max(kalan(i) for i in acik)[2]
    return u, 0.0


def _gelir(t: _Tesis, y: _Gidis, bas: int, fiyatlar, satilan) -> np.ndarray:
    """Saatlik gelir. Satılandan fazlası ucuza gider, eksiği pahalıya alınır."""
    p, g = np.asarray(fiyatlar), np.array(y.guc)
    fark = np.diff(np.array(y.unite[bas - 1 :], int), axis=0)
    if t.uniteler:
        ac = np.array([u.start_gideri_tl for u in t.uniteler])
        dur = np.array([u.durdurma_gideri_tl for u in t.uniteler])
        baslatma = np.maximum(0, fark) @ ac + np.maximum(0, -fark) @ dur
    else:
        baslatma = np.maximum(0, fark) * t.santral.makine.start_gideri_tl
    sapma = 0.0 if satilan is None else t.sapma * np.abs(p) * np.abs(g - satilan)
    return p * g - sapma - baslatma


def _oku(g: dict) -> tuple[_Tesis, dict]:
    s = Santral(**g["santral"])
    if s.makine is None:
        s = replace(s, makine=Makine(turbin_tipi="sabit", en_az_debi_orani=0.1))
    ilk = date.fromisoformat(g["baslangic"])
    gunler = [ilk + timedelta(days=i) for i in range(UFUK // 24)]
    tahmin = isletme.su_tahmini(g | {"bugunku_akis_m3s": None}, gunler)
    su = tahmin["orta"]
    ort = float(ay_serisi(g["akis_m3s"]).mean())
    can = [min(q, g.get("can_suyu_orani", 0.1) * ort) for q in su]
    f = isletme.fiyat_tahmini(g.get("ptf"), g.get("ortalama_fiyat_tl_mwh"), ilk, len(gunler))
    hacim, sapma = g["hacim_hm3"], g.get("sapma_orani", 0.03)
    _sayi("Göl hacmi", hacim)
    _sayi("Sapma bedeli", sapma)
    if not 0 <= sapma <= 1:
        raise SenaryoHatasi("Sapma bedeli %0 ile %100 arasında olmalı")
    r = {k: g["rezervuar"][k] for k in ("min_hm3", "maks_hm3")}
    if not r["min_hm3"] <= hacim <= r["maks_hm3"]:
        raise SenaryoHatasi("Şu anki göl hacmi en az ve en çok hacim arasında olmalı")
    rez = Rezervuar(**r, baslangic_hm3=hacim, dusu_egrisi=g.get("dusu_egrisi"))
    hedef = g.get("son_hacim_hm3")
    if hedef is None:
        hedef = isletme._son_hacim(r | {"baslangic_hm3": hacim}, su, can, ort)
    veri = {
        "akis": np.repeat(su, 24),
        "can": np.repeat(can, 24),
        "fiyat": np.array(f["fiyat"], float).ravel(),
        "fiyat_kaynagi": f["kaynak"],
        "su_kaynagi": tahmin["kaynak"],
    }
    return _Tesis(s, rez, hedef, sapma), veri


def _guncel_akis(tahmin: np.ndarray, olculen: float) -> np.ndarray:
    """Ölçülen akışın tahmine oranı ilk saatte tam, sonra AKIS_HAFIZASI ile azalarak uygulanır."""
    if tahmin[0] <= 0:
        return np.full(len(tahmin), max(0.0, olculen))
    fark = olculen / tahmin[0] - 1
    return tahmin * (1 + fark * np.exp(-np.arange(len(tahmin)) / AKIS_HAFIZASI))


def _dizi(ad: str, x, en_cok: int) -> list[float]:
    x = list(x or [])
    if len(x) > en_cok:
        raise SenaryoHatasi(f"{ad} en çok {en_cok} saat olabilir")
    for v in x:
        _sayi(ad, v)
    return x


def _simdi(g: dict):
    """Şu anki durum: (tesis, veri, geçmiş ünite sayıları, fiyat, satılan, akış, can suyu)."""
    t, veri = _oku(g)
    m, saat = t.santral.makine, g["saat"]
    if not isinstance(saat, int) or not 0 <= saat <= 23:
        raise SenaryoHatasi("Şu anki saat 0 ile 23 arasında olmalı")
    unite, sure = g.get("unite", 0), g.get("sure_saat", 24)
    if m.uniteler:
        calisan = g.get("calisan")
        if calisan is None:
            calisan = [u.kimlik for u in m.uniteler if u.baslangicta_calisiyor]
        hazir = {u.kimlik for u in m.uniteler if u.durum == "hazir"}
        if not set(calisan) <= hazir:
            raise SenaryoHatasi("Çalışan olarak yazılan ünite yok, bakımda veya arızalı")
        unite = tuple(u.kimlik in calisan for u in m.uniteler)
    elif not isinstance(unite, int) or not 0 <= unite <= m.unite_sayisi:
        raise SenaryoHatasi(f"Çalışan ünite 0 ile {m.unite_sayisi} arasında olmalı")
    _sayi("Son değişiklikten beri geçen süre", sure)
    if sure < 0:
        raise SenaryoHatasi("Son değişiklikten beri geçen süre negatif olamaz")
    # Son değişiklik bilinmiyor: üniteler açıksa hepsi birlikte açılmış, kapalıysa birlikte durmuş sayılır
    n = max(1, math.floor(sure))
    gecmis = [_onceki(t, unite)] + [unite] * n
    fiyatlar = veri["fiyat"].copy()
    bilinen = _dizi("Bilinen fiyat", g.get("bilinen_fiyat"), UFUK)
    fiyatlar[: len(bilinen)] = bilinen
    satilan = _dizi("Satılan güç", g.get("satilan_mw"), UFUK)
    akis = veri["akis"][saat:]
    if g.get("akis_simdi_m3s") is not None:
        _sayi("Şu anki akış", g["akis_simdi_m3s"])
        if g["akis_simdi_m3s"] < 0:
            raise SenaryoHatasi("Şu anki akış negatif olamaz")
        akis = _guncel_akis(akis, g["akis_simdi_m3s"])
    veri["bilinen_fiyat"] = max(0, len(bilinen) - saat)
    return t, veri, gecmis, fiyatlar[saat:], satilan[saat:], akis, veri["can"][saat:]


def _onceki(t: _Tesis, unite):
    """Son değişiklikten önceki çalışma."""
    if t.uniteler:
        dolu = any(unite)
        return tuple(not dolu and u.durum == "hazir" for u in t.uniteler)
    return 0 if unite else t.santral.makine.unite_sayisi


def simdiki_plan(g: dict) -> dict:
    """Santralin şu anki durumundan yarının sonuna kadar saatlik ünite ve yük planı."""
    t, veri, gecmis, p, sat, akis, can = _simdi(g)
    m, saat = t.santral.makine, g["saat"]
    q, u = _planla(t, g["hacim_hm3"], gecmis, akis, can, p, sat)
    y = _yurut(t, g["hacim_hm3"], gecmis, q, u, akis, can, p)
    dolu = None if not sat else np.r_[sat, y.guc[len(sat) :]]
    gelir = _gelir(t, y, len(gecmis), p, dolu)
    u = y.unite[len(gecmis) :]
    verim = [
        _verim(t, q, k, v, guc)
        for q, k, v, guc in zip(y.turbin, u, y.hacim[1:], y.guc, strict=True)
    ]
    if t.uniteler:
        dusu = t.rez.dusu(g["hacim_hm3"])
        en_cok, en_az = _unite_sinirlari(t, dusu)
        kapasite = [
            sum(b.debi_maks_m3s for b, c in zip(t.uniteler, k, strict=True) if c) for k in u
        ]
        ozel = {
            "yuk": [q / k if k else 0.0 for q, k in zip(y.turbin, kapasite, strict=True)],
            "unite_adlari": [b.kimlik for b in t.uniteler],
            "unite_debi": y.debiler,
            "unite_yuk": [
                [x / b.debi_maks_m3s for x, b in zip(s, t.uniteler, strict=True)] for s in y.debiler
            ],
            "unite_en_cok_mw": en_cok,
            "unite_en_az_mw": en_az,
        }
    else:
        ozel = {
            "yuk": [q / (k * t.birim) if k else 0.0 for q, k in zip(y.turbin, u, strict=True)],
            "birim_debi_m3s": t.birim,
            "unite_mw": float(_unite_gucu(t, 1.0, g["hacim_hm3"])),
            "en_az_mw": float(_unite_gucu(t, m.en_az_debi_orani, g["hacim_hm3"])),
        }
    return {
        "saat": saat,
        "fiyat": p.tolist(),
        "bilinen_fiyat": veri["bilinen_fiyat"],
        "fiyat_kaynagi": veri["fiyat_kaynagi"],
        "akis": akis.tolist(),
        "su_kaynagi": veri["su_kaynagi"],
        "unite": [_acik(k) for k in u],
        "turbin": y.turbin,
        "savak": y.savak,
        "guc": y.guc,
        "verim": verim,
        "hacim": y.hacim[1:],
        "gelir": gelir.tolist(),
        "satilan": sat,
        "hedef_hm3": t.hedef_hm3,
        "unite_sayisi": m.unite_sayisi,
        "paylasim": yuk_tablosu(t.santral, t.rez.dusu(g["hacim_hm3"])),
    } | ozel


def gip(g: dict) -> dict:
    """Gün içi piyasasında hangi saatte alıp hangi saatte satmalı?

    Satılan üretim teslim edilir veya farkı GİP'te kapatılır. Bu yüzden GİP fiyatı yazılan saatte
    üretimin değeri o fiyattır ve satılandan sapma yalnız alış satış makasına mal olur. Kapanmış
    saatlerde fark dengesizliğe düşer."""
    t, _, gecmis, p, sat, akis, can = _simdi(g)
    saat, makas = g["saat"], g.get("makas_orani", 0.01)
    _sayi("Alış satış makası", makas)
    if not 0 <= makas <= 0.5:
        raise SenaryoHatasi("Alış satış makası %0 ile %50 arasında olmalı")
    if not sat:
        raise SenaryoHatasi("Önce gün öncesinde satılan saatlik üretimi yazın")
    fiyatlar = list(g.get("gip_fiyat") or [])
    if len(fiyatlar) > UFUK:
        raise SenaryoHatasi(f"GİP fiyatı en çok {UFUK} saat olabilir")
    n = len(p)
    sat = np.r_[sat, np.zeros(max(0, 24 - saat - len(sat)))][
        :n
    ]  # bugünün yazılmayan saati: satış yok
    sapma, deger, acik = np.full(n, DENGESIZLIK), p.copy(), np.zeros(n, bool)
    for i in range(GIP_KAPANIS, len(sat)):
        x = fiyatlar[saat + i] if saat + i < len(fiyatlar) else None
        if x is None:
            continue
        _sayi("GİP fiyatı", x)
        deger[i], sapma[i], acik[i] = x, makas, True
    if not acik.any():
        raise SenaryoHatasi(
            "Alım satıma açık saat yok. En az bir saat için GİP fiyatı yazın; "
            f"en erken {saat + GIP_KAPANIS}:00 teslimatı açıktır"
        )
    # Karşılaştırma: satılan üretimi teslim eden, sapmaktan kaçınan işletme
    eski = _planla(replace(t, sapma=1.0), g["hacim_hm3"], gecmis, akis, can, p, sat)
    t = replace(t, sapma=sapma)
    yeni = _planla(t, g["hacim_hm3"], gecmis, akis, can, deger, sat)
    yollar = [_yurut(t, g["hacim_hm3"], gecmis, *x, akis, can, deger) for x in (eski, yeni)]
    tl = [_deger(t, y, len(gecmis), deger, sat) for y in yollar]
    y = yollar[int(tl[1] > tl[0])]
    islemler = []
    for i in np.flatnonzero(acik):
        lot = int((y.guc[i] - sat[i]) * 10 + math.copysign(1e-6, y.guc[i] - sat[i]))
        if lot:
            islemler.append(
                {
                    "saat": int(saat + i),
                    "yon": "sat" if lot > 0 else "al",
                    "mwh": abs(lot) / 10,
                    "fiyat": float(deger[i]),
                    "tl": lot / 10 * float(deger[i]) - abs(lot) / 10 * makas * abs(float(deger[i])),
                }
            )
    return {
        "saat": saat,
        "islemler": islemler,
        "kazanc_tl": max(0.0, tl[1] - tl[0]),
        "nakit_tl": sum(x["tl"] for x in islemler),
        "satilan": sat.tolist(),
        "once": yollar[0].guc,
        "sonra": y.guc,
        "hacim_once": yollar[0].hacim[1:],
        "hacim_sonra": y.hacim[1:],
        "fiyat": p.tolist(),
        "gip": [float(x) if a else None for x, a in zip(deger, acik, strict=True)],
        "acik": acik.tolist(),
    }


def _verim(t: _Tesis, q: float, u, hacim: float, guc: float) -> float | None:
    if t.uniteler:
        net = net_dusu(t.santral, q, t.rez.dusu(hacim))
        return guc * 1000 / (9.81 * q * net) if q > 0 and net > 0 else None
    return dusu_ve_verim(t.santral, q, u, t.rez.dusu(hacim))[1] if u else None


def _unite_gucu(t: _Tesis, oran: float, hacim: float) -> float:
    """Tek ünitenin `oran` x tam debideki gücü, MW."""
    return santral_gucu_mw(t.santral, oran * t.birim, 1, t.rez.dusu(hacim)) if oran > 0 else 0.0


def _unite_sinirlari(t: _Tesis, dusu: float | None) -> tuple[list[float], list[float]]:
    """Her ünitenin tek başına en çok ve en az debideki gücü, MW."""
    n, sonuc = len(t.uniteler), ([], [])
    for i, u in enumerate(t.uniteler):
        for liste, q in zip(sonuc, (u.debi_maks_m3s, u.debi_min_m3s), strict=True):
            liste.append(unite_gucleri_mw(t.santral, [q * (k == i) for k in range(n)], dusu)[i])
    return sonuc


def _farkli_yuk_tablosu(santral: Santral, dusu_m: float | None) -> dict:
    """Farklı ünitelerde hangi debide hangi üniteler: en iyi olduğu debi bulunan her durumun eğrisi."""
    uniteler, tam = santral.makine.uniteler, santral.turbin_maks_m3s
    debiler = np.linspace(0.02 * tam, tam, 120)
    brut = None if dusu_m is None else [dusu_m] * len(debiler)
    egriler = {}
    for durum in calisma_durumlari(uniteler):
        acik = durum_uniteleri(santral, durum)
        if acik:
            egriler[" + ".join(uniteler[i].kimlik for i in acik)] = paylastir(
                santral, acik, debiler, brut
            )[1]
    if not egriler:
        return {"debi": debiler.tolist(), "verim": [], "araliklar": [], "adlar": []}
    adlar, tablo = list(egriler), np.array(list(egriler.values()))
    en_iyi = np.argmax(tablo, axis=0)
    araliklar = []
    for k, q in enumerate(debiler):
        if not np.isfinite(tablo[en_iyi[k], k]):
            continue
        ad = adlar[en_iyi[k]]
        if not araliklar or araliklar[-1]["ad"] != ad:
            araliklar.append({"ad": ad, "bas_m3s": float(q), "son_m3s": float(q)})
        araliklar[-1]["son_m3s"] = float(q)
    su_gucu = 9.81 * debiler * (santral.net_dusu_m if dusu_m is None else dusu_m) / 1000
    secilen = [a for a in adlar if any(x["ad"] == a for x in araliklar)]
    return {
        "debi": debiler.tolist(),
        "adlar": secilen,
        "verim": [
            [
                float(p / w) if np.isfinite(p) else None
                for p, w in zip(egriler[a], su_gucu, strict=True)
            ]
            for a in secilen
        ],
        "araliklar": araliklar,
    }


def yuk_tablosu(santral: Santral, dusu_m: float | None = None) -> dict:
    """Santral debisine göre her ünite sayısının gücü ve en iyi sayının değiştiği debiler.

    Üniteler eş olduğu için debi eşit paylaşılır."""
    m, tam = santral.makine, santral.turbin_maks_m3s
    if m.uniteler:
        return _farkli_yuk_tablosu(santral, dusu_m)
    birim = tam / m.unite_sayisi
    debiler = np.linspace(birim * max(0.02, m.en_az_debi_orani), tam, 120)
    egriler = []
    for u in range(1, m.unite_sayisi + 1):
        egriler.append(
            [
                santral_gucu_mw(santral, float(q), u, dusu_m)
                if u * birim * m.en_az_debi_orani - 1e-9 <= q <= u * birim + 1e-9
                else None
                for q in debiler
            ]
        )
    en_iyi = [
        max(
            (k for k in range(m.unite_sayisi) if egriler[k][i] is not None),
            key=lambda k: egriler[k][i],
            default=None,
        )
        for i in range(len(debiler))
    ]
    brut = santral.net_dusu_m if dusu_m is None else dusu_m
    su_gucu = 9.81 * debiler * brut / 1000
    araliklar = []
    for q, k in zip(debiler, en_iyi, strict=True):
        if k is None:
            continue
        if not araliklar or araliklar[-1]["unite"] != k + 1:
            araliklar.append({"unite": k + 1, "bas_m3s": float(q), "son_m3s": float(q)})
        araliklar[-1]["son_m3s"] = float(q)
    return {
        "debi": debiler.tolist(),
        "verim": [
            [None if p is None else p / w for p, w in zip(e, su_gucu, strict=True)] for e in egriler
        ],
        "araliklar": araliklar,
    }


def _sapma_serisi(uretec, n: int, sapma: float, hafiza: float) -> np.ndarray:
    """Ortalaması 1, birbirine bağlı saatlik çarpanlar."""
    a = math.exp(-1 / hafiza)
    x = np.empty(n)
    x[0] = uretec.standard_normal()
    for i in range(1, n):
        x[i] = a * x[i - 1] + math.sqrt(1 - a * a) * uretec.standard_normal()
    return np.exp(sapma * x - sapma**2 / 2)


def deneme(g: dict) -> dict:
    """Uydurma günlerde üç işletme: sabit plan, gün içinde yenilenen plan, geleceği bilen plan.

    Tahminle bir gün önce plan yapılır ve saatlik üretim satılır. Sonra gerçek fiyat ve akış gelir."""
    t, veri = _oku(g)
    gun, tohum = g.get("deneme_gunu", 5), g.get("tohum", 1)
    if not isinstance(gun, int) or not 1 <= gun <= EN_COK_GUN:
        raise SenaryoHatasi(f"Deneme 1 ile {EN_COK_GUN} gün arasında olmalı")
    su_hata, fiyat_hata = g.get("su_hatasi", 0.2), g.get("fiyat_hatasi", 0.1)
    for ad, x in (("Akış tahmin hatası", su_hata), ("Fiyat tahmin hatası", fiyat_hata)):
        _sayi(ad, x)
        if not 0 <= x <= 1:
            raise SenaryoHatasi(f"{ad} %0 ile %100 arasında olmalı")
    uretec = np.random.default_rng(tohum)
    m = t.santral.makine
    basta = m.bastaki_unite
    if m.uniteler:
        basta = tuple(u.baslangicta_calisiyor for u in m.uniteler)
    gecmis = [_onceki(t, basta)] + [basta] * 24
    # Yarın için karar bugünkü denemelerde aynıdır: plan yalnız tahmini görür
    plan_q, plan_u = _planla(t, g["hacim_hm3"], gecmis, veri["akis"], veri["can"], veri["fiyat"])
    y0 = _yurut(
        t,
        g["hacim_hm3"],
        gecmis,
        plan_q,
        plan_u,
        veri["akis"][:24],
        veri["can"][:24],
        veri["fiyat"][:24],
    )
    satilan = np.array(y0.guc)
    gunler, basla = [], time.monotonic()
    for i in range(gun):
        if gunler and time.monotonic() - basla > BUTCE_S:
            break
        akis = veri["akis"] * _sapma_serisi(uretec, UFUK, su_hata, AKIS_HAFIZASI)
        fiyatlar = veri["fiyat"] * _sapma_serisi(uretec, UFUK, fiyat_hata, FIYAT_HAFIZASI)
        fiyatlar = np.minimum(fiyatlar, np.maximum(fiyat.AZAMI_FIYAT_TL_MWH, veri["fiyat"]))
        gunler.append(
            _bir_gun(t, veri, gecmis, (plan_q, plan_u), satilan, akis, fiyatlar, g["hacim_hm3"], i)
        )
    ozet = {
        ad: {
            "gelir_tl": float(np.mean([d["sonuc"][ad]["toplam_tl"] for d in gunler])),
            "savak_hm3": float(np.mean([d["sonuc"][ad]["savak_hm3"] for d in gunler])),
        }
        for ad in ("sabit", "yenilenen", "bilen")
    }
    return {
        "gunler": [{"sonuc": d["sonuc"], "yenileme": d["yenileme"]} for d in gunler],
        "ayrinti": gunler[0]["ayrinti"],
        "kayit": gunler[0]["kayit"],
        "ozet": ozet,
        "kazanan_gun": sum(
            d["sonuc"]["yenilenen"]["toplam_tl"] > d["sonuc"]["sabit"]["toplam_tl"] for d in gunler
        ),
        "unite_sayisi": m.unite_sayisi,
    }


def _yurut(t, hacim, gecmis, q, u, akis, can, fiyatlar) -> _Gidis:
    y = _Gidis([hacim], list(gecmis), [], [], [])
    for i in range(len(akis)):
        k = u[i] if t.uniteler else int(u[i])
        _uygula(t, y, float(q[i]), k, float(akis[i]), float(can[i]), float(fiyatlar[i]))
    return y


def _bir_gun(t, veri, gecmis, plan, satilan, akis, fiyatlar, hacim, no) -> dict:
    can, b = veri["can"], len(gecmis)
    yollar = {"sabit": _yurut(t, hacim, gecmis, *plan, akis[:24], can[:24], fiyatlar)}
    q, u = _planla(t, hacim, gecmis, akis, can, fiyatlar)
    yollar["bilen"] = _yurut(t, hacim, gecmis, q, u, akis[:24], can[:24], fiyatlar)

    y, kayit, kullanilan = _Gidis([hacim], list(gecmis), [], [], []), [], None
    q, u = plan
    for k in range(24):
        neden = []
        if k == 0:
            neden.append("bugünün PTF'si belli")
        if k == PTF_SAATI:
            neden.append("yarının PTF'si belli")
        if kullanilan is None or abs(akis[k] - kullanilan[0]) > DEGISTI * max(kullanilan[0], 1e-9):
            neden.append("akış değişti")
        if neden:
            tahmin = _guncel_akis(veri["akis"][k:], akis[k])
            bilinen = UFUK if k >= PTF_SAATI else 24
            p = np.r_[fiyatlar[k:bilinen], veri["fiyat"][bilinen:]]
            eski = None if not kayit else u[0]
            onceki = y.turbin[-1] if y.turbin else None
            q, u = _yenile(
                t, y.hacim[-1], y.unite, tahmin, can[k:], p, satilan[k:24], (q, u), onceki
            )
            kullanilan = tahmin
            kayit.append(
                {
                    "saat": k,
                    "neden": " ve ".join(neden),
                    "akis": float(akis[k]),
                    "unite": _acik(u[0]),
                    "eski_unite": None if eski is None else _acik(eski),
                    "debi": float(q[0]),
                }
            )
        karar = u[0] if t.uniteler else int(u[0])
        _uygula(t, y, float(q[0]), karar, float(akis[k]), float(can[k]), float(fiyatlar[k]))
        q, u, kullanilan = q[1:], u[1:], kullanilan[1:]
    yollar["yenilenen"] = y

    sonuc, ayrinti = {}, {}
    for ad, x in yollar.items():
        gelir = _gelir(t, x, b, fiyatlar[:24], None if ad == "bilen" else satilan)
        kalan = _kalan_suyun_geliri(t, x, akis, can, fiyatlar)
        sonuc[ad] = {
            "gun_tl": float(gelir.sum()),
            "yarin_tl": kalan,
            "toplam_tl": float(gelir.sum()) + kalan,
            "enerji_mwh": float(np.sum(x.guc)),
            "savak_hm3": float(np.sum(x.savak) * HM3_CARPANI),
            "zorunlu_saat": x.zorunlu,
            "hizli_saat": _hizli_degisim(t, x, b),
            "son_hacim_hm3": x.hacim[-1],
        }
        if no == 0:
            ayrinti[ad] = {
                "guc": x.guc,
                "unite": [_acik(k) for k in x.unite[b:]],
                "hacim": x.hacim[1:],
                "gelir": gelir.tolist(),
            }
    if no == 0:
        ayrinti |= {
            "satilan": satilan.tolist(),
            "akis": akis[:24].tolist(),
            "akis_tahmin": veri["akis"][:24].tolist(),
            "fiyat": fiyatlar[:24].tolist(),
            "fiyat_tahmin": veri["fiyat"][:24].tolist(),
        }
    return {"sonuc": sonuc, "yenileme": len(kayit), "ayrinti": ayrinti, "kayit": kayit}


def _kalan_suyun_geliri(t: _Tesis, x: _Gidis, akis, can, fiyatlar) -> float:
    """Günü farklı hacimle bitiren işletmeler, ertesi günün aynı fiyat ve suyla geliriyle karşılaştırılır."""
    q, u = _planla(t, x.hacim[-1], x.unite, akis[24:], can[24:], fiyatlar[24:], onceki=x.turbin[-1])
    y = _yurut(t, x.hacim[-1], x.unite, q, u, akis[24:], can[24:], fiyatlar[24:])
    return _deger(t, y, len(x.unite), fiyatlar[24:], None)


def _deger(t: _Tesis, y: _Gidis, bas: int, fiyatlar, satilan) -> float:
    """Dönemin geliri. Ünite kuralları yüzünden hedef hacme tam varılamayabilir; aradaki su ortalama
    fiyattan sayılır."""
    if satilan is not None and len(satilan):
        satilan = np.r_[satilan, y.guc[len(satilan) :]]
    else:
        satilan = None
    dusu = t.rez.dusu(t.hedef_hm3) or t.santral.net_dusu_m
    mwh_hm3 = 9.81 * dusu * t.santral.satis_verimi / 3.6
    artan = (y.hacim[-1] - t.hedef_hm3) * mwh_hm3 * float(np.mean(fiyatlar))
    return float(_gelir(t, y, bas, fiyatlar, satilan).sum()) + artan
