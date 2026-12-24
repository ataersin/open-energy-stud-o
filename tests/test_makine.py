"""Beklenen değerler elle, 0005 kurallarından hesaplanmıştır."""

from dataclasses import replace

import pytest

from hesplan.kaskat import Baglanti, Kaskat
from hesplan.makine import Makine, boru_kaybi_m, kurulu_guc_mw, santral_gucu_mw
from hesplan.planlayici import CozumYok, planla, planla_kaskat
from hesplan.senaryo import Rezervuar, Santral, SenaryoHatasi
from hesplan.simulator import duz_isletme, simule_et

# 100 m düşü, 0,9 verim: 0,8829 MW/(m3/s). Tek ünite 10 m3/s ise 8,829 MW.
MW = 8.829


def ac_kapa(ornek, fiyat, su_saati, **makine):
    """Yalnız tam debide çalışan tek ünite; `su_saati` saat yetecek su var, sonunda boş."""
    n = len(fiyat)
    return replace(
        ornek(),
        santral=Santral(
            100, 0.9, 10, makine=Makine("sabit", en_az_debi_orani=1, en_az_durus_saat=1, **makine)
        ),
        rezervuar=Rezervuar(0, 1, 0.036 * su_saati, 0),
        giris_m3s=(0.0,) * n,
        can_suyu_m3s=(0.0,) * n,
        fiyat_tl_mwh=tuple(1000.0 * f for f in fiyat),
    )


def test_en_az_calisma_suresi(ornek):
    fiyat = (1, 1, 5, 1, 4, 4)
    serbest = planla(ac_kapa(ornek, fiyat, 3, en_az_calisma_saat=1))
    assert serbest.unite == (0, 0, 1, 0, 1, 1)
    assert serbest.gelir_tl == pytest.approx(MW * 13_000, rel=1e-6)
    # Üç saat kesintisiz: 5+1+4 = 10, 1+4+4 = 9
    uc_saat = planla(ac_kapa(ornek, fiyat, 3, en_az_calisma_saat=3))
    assert uc_saat.unite == (0, 0, 1, 1, 1, 0)
    assert uc_saat.gelir_tl == pytest.approx(MW * 10_000, rel=1e-6)


def test_en_az_durus_suresi(ornek):
    # 1. ve 3. saat 5'er; aradaki duruş 1 saat. İki saat duruş gerekince 1. ve 4. saat: 5+3
    s = ac_kapa(ornek, (5, 0.1, 5, 3), 2, en_az_calisma_saat=1)
    assert planla(s).gelir_tl == pytest.approx(MW * 10_000, rel=1e-6)
    iki = replace(
        s, santral=replace(s.santral, makine=replace(s.santral.makine, en_az_durus_saat=2))
    )
    assert planla(iki).gelir_tl == pytest.approx(MW * 8_000, rel=1e-6)


def test_start_gideri_baslangic_sayisini_azaltir(ornek):
    # İki start 13.000 x MW - 2G, tek start 10.000 x MW - G. Eşik G = 3.000 x MW = 26.487 TL
    fiyat = (1, 1, 5, 1, 4, 4)
    az = planla(ac_kapa(ornek, fiyat, 3, en_az_calisma_saat=1, start_gideri_tl=26_000))
    cok = planla(ac_kapa(ornek, fiyat, 3, en_az_calisma_saat=1, start_gideri_tl=27_000))
    assert (az.start_sayisi, cok.start_sayisi) == (2, 1)
    assert az.gelir_tl == pytest.approx(MW * 13_000 - 52_000, rel=1e-6)
    assert cok.gelir_tl == pytest.approx(MW * 10_000 - 27_000, rel=1e-6)
    assert sum(cok.gelir_adim_tl) == pytest.approx(cok.gelir_tl)


def test_bastaki_unite_start_sayilmaz(ornek):
    s = ac_kapa(ornek, (5, 1), 1, en_az_calisma_saat=1, start_gideri_tl=1000, bastaki_unite=1)
    assert planla(s).start_sayisi == 0


def test_kar_etmeyen_start_yapilmaz(ornek):
    s = ac_kapa(ornek, (1, 1, 1), 3, start_gideri_tl=1e6)
    assert planla(s).gelir_tl == 0


@pytest.mark.parametrize(
    ("makine", "oran", "beklenen"),
    [
        (Makine("kaplan"), 0.75, 1.0),
        (Makine("kaplan"), 0.375, 1 - 3.5 / 64),
        (Makine("uskur"), 1.0, 1.0),
        # nq = 60, tepe = 0,65 x 60^0,05 = 0,797671; tam yükte düşüş 0,0072 x 60^0,4 = 0,037033
        (Makine("francis"), 0.797671, 1.0),
        (Makine("francis"), 1.0, 0.962967),
        # üs 2,77: 1 - 1,25 x (0,297671/0,797671)^2,77
        (Makine("francis"), 0.5, 0.918512),
        (Makine("pelton", jet_sayisi=2), 0.664, 1.0),
        (Makine("capraz"), 1.0, 1.0),
        (Makine("ozel", verim_egrisi=[[0.4, 0.6], [0.8, 0.9], [1, 0.8]]), 0.6, 0.75 / 0.9),
        (Makine("sabit"), 0.1, 1.0),
    ],
)
def test_goreli_verim(makine, oran, beklenen):
    assert makine.goreli_verim(oran, 100) == pytest.approx(beklenen, abs=1e-5)


def test_boru_kaybi():
    # 20 m3/s, 3 m çap: hız 2,8294 m/s, Re 7,47e6. Colebrook-White kökü ayrı bir çözücüyle
    # (brentq) f 0,0103707; 600 m boruda 0,8463 m. Eski Swamee-Jain yaklaşımı 0,8518 m veriyordu
    assert boru_kaybi_m(20, 3, 600, 0.1) == pytest.approx(0.8463, rel=1e-3)


def test_guc_boru_kaybini_dusurur():
    # Yarım debide kayıp dörtte bire iner: 10 m3/s, 100 - 2 = 98 m
    santral = Santral(100, 0.9, 20, makine=Makine("sabit", 2, boru_kaybi_m=8))
    assert santral_gucu_mw(santral, 10, 1) == pytest.approx(9.81 * 10 * 98 * 0.9 / 1000)
    assert santral_gucu_mw(santral, 20, 2) == pytest.approx(9.81 * 20 * 92 * 0.9 / 1000)


def test_simulator_unite_ihlallerini_bulur(ornek):
    s = ac_kapa(ornek, (1,) * 5, 3, en_az_calisma_saat=2)
    s = replace(s, santral=replace(s.santral, makine=replace(s.santral.makine, en_az_durus_saat=2)))
    sonuc = simule_et(s, (10, 0, 5, 0, 0), (0,) * 5, (1, 0, 1, 0, 0))
    assert sorted(((i.tur, i.adim) for i in sonuc.ihlaller), key=lambda x: x[1]) == [
        ("ünite erken durdu", 1),
        ("ünite erken açıldı", 2),
        ("ünite en az debinin altında", 2),
        ("ünite erken durdu", 3),
    ]


def test_ornekte_unitelerle_plan(ornek):
    s = ornek(santral={"makine": Makine("francis", 2, start_gideri_tl=2000, boru_kaybi_m=2)})
    plan = planla_kaskat(Kaskat("k", (s,)))
    sonuc = plan.santraller[0]
    assert sonuc.gelir_tl > duz_isletme(s).gelir_tl
    assert 0 <= plan.ust_sinir_tl - plan.gelir_tl < 3e-3 * plan.gelir_tl
    assert sonuc.gelir_tl < planla(ornek()).gelir_tl  # kayıpsız ideal türbin daha çok üretir


def test_uzun_donem_pencerelerle_cozulur(ornek):
    kisa = ornek(santral={"makine": Makine("francis", 2, start_gideri_tl=2000)})
    alan = {ad: getattr(kisa, ad) * 13 for ad in ("giris_m3s", "can_suyu_m3s", "fiyat_tl_mwh")}
    uzun = replace(kisa, **alan)
    kaskat = Kaskat("k", (uzun, replace(uzun, giris_m3s=(5.0,) * 312)), (Baglanti(2, (20, 20)),))
    plan = planla_kaskat(kaskat)
    assert not plan.ihlal_var
    # Aynı gün 13 kez tekrarlanır: günlük en iyi planın 13 katından az olamaz
    assert plan.santraller[0].gelir_tl + plan.santraller[1].gelir_tl > 13 * planla(kisa).gelir_tl
    assert plan.gelir_tl > 0.97 * plan.ust_sinir_tl


def test_unite_sinirlari_yuzunden_plan_yoksa_aciklar(ornek):
    # Türbinden en az 3 m3/s geçmeli; ünitenin en az debisi 60 ve savak kapalı
    s = ornek(
        santral={
            "can_suyu_yolu": "turbin",
            "savak_maks_m3s": 0,
            "makine": Makine("sabit", en_az_debi_orani=1),
        }
    )
    with pytest.raises(CozumYok, match="ünitelerin en az debisi"):
        planla(s)


@pytest.mark.parametrize(
    ("alanlar", "mesaj"),
    [
        ({"turbin_tipi": "buhar"}, "turbin_tipi"),
        ({"unite_sayisi": 0}, "unite_sayisi"),
        ({"bastaki_unite": 2}, "bastaki_unite"),
        ({"boru_capi_m": 2}, "birlikte"),
        ({"turbin_tipi": "ozel"}, "iki"),
        ({"cap": 2}, "bilinmeyen"),
    ],
)
def test_hatali_makine(alanlar, mesaj):
    with pytest.raises(SenaryoHatasi, match=mesaj):
        Santral(100, 0.9, 20, makine=alanlar)


def test_boru_kaybi_dusunun_ucte_birini_gecemez():
    with pytest.raises(SenaryoHatasi, match="üçte bir"):
        Santral(30, 0.9, 20, makine={"boru_kaybi_m": 10})


def test_kurulu_guc_elle():
    # Sabit verim: 9,81 x 20 x 50 x 0,9 / 1000 = 8,829 MW; iletim kaybı kurulu gücü değiştirmez
    s = Santral(net_dusu_m=50, verim=0.9, turbin_maks_m3s=20, iletim_kaybi_orani=0.1)
    assert kurulu_guc_mw(s) == pytest.approx(8.829)
    # Kendi eğrisi tam yükte 1 olan makine, tam debide 5 m boru kaybı: 9,81 x 20 x 45 x 0,9 / 1000
    m = {"turbin_tipi": "ozel", "verim_egrisi": [[0.4, 0.8], [1, 1]], "boru_kaybi_m": 5}
    s = Santral(net_dusu_m=50, verim=0.9, turbin_maks_m3s=20, makine=m, iletim_kaybi_orani=0.1)
    assert kurulu_guc_mw(s) == pytest.approx(7.9461)
