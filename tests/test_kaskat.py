"""Beklenen değerler elle hesaplanmıştır. İki santralde de k = 0,70632 MW/(m3/s)."""

from dataclasses import replace

import pytest

from hesplan.kaskat import Baglanti, Kaskat, duz_isletme_kaskat, simule_kaskat
from hesplan.planlayici import CozumYok, planla, planla_kaskat
from hesplan.senaryo import SenaryoHatasi

K = 0.70632
YAKIN = {"rel": 1e-6}


@pytest.fixture
def ikili(ornek):
    """Üstte depolu, altta hacmi sabit (nehir tipi) iki santral."""

    def kur(fiyat, gecikme=1, gecmis=0.0, ust=None, alt=None, **santral):
        n = len(fiyat)
        ortak = {"fiyat_tl_mwh": fiyat, "can_suyu_m3s": (0,) * n, "giris_m3s": (0,) * n}
        sabit = {"min_hm3": 1, "maks_hm3": 1, "baslangic_hm3": 1}
        a = ornek(**ortak | {"ad": "Üst"} | (ust or {}))
        b = ornek(rezervuar=sabit, santral=santral, **ortak | {"ad": "Alt"} | (alt or {}))
        return Kaskat("ikili", (a, b), (Baglanti(gecikme, (gecmis,) * gecikme),))

    return kur


def on_birim_su(kaskat):
    """Üst rezervuarda tam bir adımda 10 m3/s'lik kullanılabilir su bırakır."""
    ust = kaskat.santraller[0]
    ust = replace(ust, rezervuar=replace(ust.rezervuar, son_min_hm3=5 - 0.036))
    return replace(kaskat, santraller=(ust, *kaskat.santraller[1:]))


def test_ortak_plan_alttaki_fiyati_da_gorur(ikili):
    # 10 m3/s'lik su üstte t anında, altta t+1'de üretir: gelir k x 10 x (f[t] + f[t+1])
    # t=0: 2000 + 3000 = 5000, t=1: 3000 + 0. Üst santral tek başına olsa t=1'i seçerdi.
    kaskat = on_birim_su(ikili((2000, 3000, 0)))
    s = planla_kaskat(kaskat)
    assert s.gelir_tl == pytest.approx(K * 10 * 5000, **YAKIN)
    assert s.santraller[0].turbin_m3s == pytest.approx((10, 0, 0), abs=1e-5)
    assert s.santraller[1].turbin_m3s == pytest.approx((0, 10, 0), abs=1e-5)
    assert planla(kaskat.santraller[0]).turbin_m3s == pytest.approx((0, 10, 0), abs=1e-5)


def test_yoldaki_su_ve_sistem_dengesi(ikili):
    # Üst her adım 20, can suyu 2 baypas; altta ilk 2 adım geçmişten gelen 7 m3/s
    kaskat = ikili((1000,) * 5, gecikme=2, gecmis=7.0, ust={"can_suyu_m3s": (2,) * 5})
    s = simule_kaskat(kaskat, [((20,) * 5, (0,) * 5), ((7, 7, 22, 22, 22), (0,) * 5)])
    assert s.ustten_gelen_m3s[1] == pytest.approx((7, 7, 22, 22, 22))
    assert s.santraller[1].hacim_hm3 == pytest.approx((1,) * 5)
    assert s.yolda_ilk_hm3 == pytest.approx((14 * 0.0036,))
    assert s.yolda_son_hm3 == pytest.approx((44 * 0.0036,))
    assert abs(s.hacim_artigi_m3) < 1


def test_duz_isletme_elle(ikili):
    # Üst gelen 30'u, alt ilk saatte 10 + 5'i, sonra 30 + 5'i türbinler
    kaskat = ikili(
        (1000, 2000), gecmis=10.0, ust={"giris_m3s": (30, 30)}, alt={"giris_m3s": (5, 5)}
    )
    s = duz_isletme_kaskat(kaskat)
    assert s.gelir_tl == pytest.approx(K * (30 * 1000 + 30 * 2000 + 15 * 1000 + 35 * 2000))
    assert planla_kaskat(kaskat).gelir_tl >= s.gelir_tl


def test_gecikme_donemden_uzunsa_alt_yalniz_gecmisi_gorur(ikili):
    kaskat = on_birim_su(ikili((1000, 1000), gecikme=5, gecmis=4.0))
    s = planla_kaskat(kaskat)
    assert s.gelir_tl == pytest.approx(K * 1000 * (10 + 4 + 4), **YAKIN)


def test_sifir_gecikme(ikili):
    s = planla_kaskat(on_birim_su(ikili((1000, 3000), gecikme=0)))
    assert s.gelir_tl == pytest.approx(K * 10 * (3000 + 3000), **YAKIN)


def test_son_enerji_ustte_saklanir(ikili):
    # Fiyat sıfır: hiçbir plan gelir getirmez, su iki santralden geçebileceği üstte kalmalı
    kaskat = on_birim_su(ikili((0, 0, 0)))
    alt = kaskat.santraller[1]
    alt = replace(alt, rezervuar=replace(alt.rezervuar, maks_hm3=2))
    s = planla_kaskat(replace(kaskat, santraller=(kaskat.santraller[0], alt)))
    assert s.santraller[0].son_hacim_hm3 == pytest.approx(5, abs=1e-6)


def test_uc_santral(ikili, ornek):
    kaskat = on_birim_su(ikili((1000, 2000, 4000)))
    uclu = Kaskat(
        "üçlü",
        (*kaskat.santraller, replace(kaskat.santraller[1], ad="En alt")),
        (*kaskat.baglantilar, Baglanti(1, (0.0,))),
    )
    assert planla_kaskat(uclu).gelir_tl == pytest.approx(K * 10 * 7000, **YAKIN)


def test_tani_santral_adiyla(ikili):
    # Alt sabit hacimli, savak 10 ile sınırlı: geçmişten 80 gelir, 60 türbin + 10 savak, 10 aşım
    kaskat = ikili((1000, 1000), gecmis=80.0, savak_maks_m3s=10)
    with pytest.raises(CozumYok, match=r"2\. Alt: Savak kapasitesi .* 10\.000 m3/s"):
        planla_kaskat(kaskat)


def test_tani_eksik_can_suyu_alta_ulasmaz(ikili):
    # Üst boş ve 1 m3/s alıyor, can suyu 3: 2 eksik. Alta yalnız 1 ulaşır, altın can suyu 1: yeter.
    bos = {"min_hm3": 2, "maks_hm3": 8, "baslangic_hm3": 2, "son_min_hm3": 2}
    kaskat = ikili(
        (1000,) * 3,
        gecmis=1.0,
        ust={"rezervuar": bos, "giris_m3s": (1,) * 3, "can_suyu_m3s": (3,) * 3},
        alt={"can_suyu_m3s": (1,) * 3},
    )
    with pytest.raises(CozumYok) as hata:
        planla_kaskat(kaskat)
    ust, alt = hata.value.tanilar.values()
    assert ust.can_suyu_eksik_m3s == pytest.approx((2,) * 3, abs=1e-5)
    assert max(alt.can_suyu_eksik_m3s) == pytest.approx(0, abs=1e-5)


@pytest.mark.parametrize(
    ("baglanti", "mesaj"),
    [
        (Baglanti(1.5, (0, 0)), "katı"),
        (Baglanti(2, (0,)), "2 adım"),
        (Baglanti(1, (-1,)), "negatif"),
    ],
)
def test_hatali_baglanti(ikili, baglanti, mesaj):
    k = ikili((1000, 1000))
    with pytest.raises(SenaryoHatasi, match=mesaj):
        replace(k, baglantilar=(baglanti,))


def test_farkli_fiyat_reddedilir(ikili):
    k = ikili((1000, 1000))
    with pytest.raises(SenaryoHatasi, match="fiyat_tl_mwh"):
        replace(k, santraller=(k.santraller[0], replace(k.santraller[1], fiyat_tl_mwh=(1, 1))))
