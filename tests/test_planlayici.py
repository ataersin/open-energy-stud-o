"""Beklenen değerler elle hesaplanmıştır. k = 0,70632 MW/(m3/s), tam debi 60 m3/s.

Fiyatlar: 12 saat 1.000, 8 saat 3.000, 4 saat 4.000 TL/MWh.
"""

import pytest

from hesplan.planlayici import CozumYok, planla, tani_koy
from hesplan.simulator import duz_isletme

K = 0.70632
YAKIN = {"rel": 1e-6}


def test_a_temel(ornek):
    # Su: 27 x 24 = 648. 240'ı 4.000 TL'lik, kalan 408'i 3.000 TL'lik saatlere gider.
    s = planla(ornek())
    assert s.gelir_tl == pytest.approx(K * (240 * 4000 + 408 * 3000), **YAKIN)
    assert s.enerji_mwh == pytest.approx(K * 648, **YAKIN)
    assert s.savak_hm3 == pytest.approx(0, abs=1e-6)
    assert s.son_hacim_hm3 == pytest.approx(5, abs=1e-6)
    assert s.gelir_tl / duz_isletme(ornek()).gelir_tl == pytest.approx(1.5556, abs=1e-4)


def test_b_can_suyu_turbinden(ornek):
    # Su: 720. Ucuz 12 saatte zorunlu 3 m3/s = 36; 240'ı 4.000, 444'ü 3.000 TL'lik saatlere.
    s = planla(ornek(santral={"can_suyu_yolu": "turbin"}))
    assert s.gelir_tl == pytest.approx(K * (240 * 4000 + 444 * 3000 + 36 * 1000), **YAKIN)
    assert s.enerji_mwh == pytest.approx(K * 720, **YAKIN)


def test_c_son_hacim_serbest(ornek):
    # Rezervuardaki su her saat tam debiye yeter: 5 + 0,0036 x (648 - 1440) = 2,1488 hm3
    s = planla(ornek(rezervuar={"son_min_hm3": 2}))
    assert s.gelir_tl == pytest.approx(K * 60 * 52_000, **YAKIN)
    assert s.son_hacim_hm3 == pytest.approx(2.1488, abs=1e-6)


def test_d_dolu_rezervuarda_zorunlu_savak(ornek):
    # 80 - 3 - 60 = 17 m3/s savaklanır
    s = planla(ornek(giris_m3s=80, rezervuar={"baslangic_hm3": 8}))
    assert s.gelir_tl == pytest.approx(K * 60 * 52_000, **YAKIN)
    assert s.savak_hm3 == pytest.approx(17 * 24 * 0.0036, **YAKIN)


def test_e_minimum_hacimde_can_suyu_yetmez(ornek):
    senaryo = ornek(giris_m3s=2, rezervuar={"baslangic_hm3": 2})
    with pytest.raises(CozumYok, match="1.000 m3/s") as hata:
        planla(senaryo)
    # 3 istenir, 2 gelir: her saat 1 m3/s eksik
    assert hata.value.tani.can_suyu_eksik_m3s == pytest.approx([1] * 24, abs=1e-5)
    assert hata.value.tani.son_hacim_eksik_hm3 == pytest.approx(0, abs=1e-6)


def test_f_sifir_fiyatta_su_saklanir(ornek):
    # Gelen 67 x 24 = 1608, rezervuara sığan 3 / 0,0036 = 833,33. Savak olmasın diye 774,67
    # türbinlenir: 720'si fiyatlı 12 saatte, kalanı 0 TL'lik saatlerde.
    fiyat = [0 if f == 1000 else f for f in ornek().fiyat_tl_mwh]
    s = planla(ornek(giris_m3s=70, fiyat_tl_mwh=fiyat))
    assert s.gelir_tl == pytest.approx(K * 60 * (8 * 3000 + 4 * 4000), **YAKIN)
    assert s.savak_hm3 == pytest.approx(0, abs=1e-5)
    assert s.son_hacim_hm3 == pytest.approx(8, abs=1e-5)
    assert s.enerji_mwh == pytest.approx(K * (1608 - 3 / 0.0036), rel=1e-5)


def test_negatif_fiyatta_uretim_durur(ornek):
    s = planla(ornek(fiyat_tl_mwh=-100))
    assert s.enerji_mwh == pytest.approx(0, abs=1e-4)


def test_on_bes_dakikalik_adim_ayni_geliri_verir(ornek):
    saatlik = ornek()
    dortlu = {
        ad: [x for x in getattr(saatlik, ad) for _ in range(4)]
        for ad in ("giris_m3s", "can_suyu_m3s", "fiyat_tl_mwh")
    }
    s = planla(ornek(adim_saat=0.25, **dortlu))
    assert s.gelir_tl == pytest.approx(K * (240 * 4000 + 408 * 3000), **YAKIN)


def test_tani_once_son_hacmi_gevsetir(ornek):
    # 24 saatte 1 m3/s açık, rezervuardan karşılanır: 24 x 0,0036 hm3
    t = tani_koy(ornek(giris_m3s=2))
    assert t.son_hacim_eksik_hm3 == pytest.approx(0.0864, abs=1e-6)
    assert max(t.can_suyu_eksik_m3s) == pytest.approx(0, abs=1e-6)


def test_tani_turbin_yolunda_can_suyu(ornek):
    senaryo = ornek(
        giris_m3s=2, rezervuar={"baslangic_hm3": 2}, santral={"can_suyu_yolu": "turbin"}
    )
    with pytest.raises(CozumYok, match="1.000 m3/s"):
        planla(senaryo)


def test_tani_savak_kapasitesi(ornek):
    # Dolu rezervuarda 17 m3/s savaklanmalı, kapasite 10: toplam 7 x 24 aşım
    senaryo = ornek(giris_m3s=80, rezervuar={"baslangic_hm3": 8}, santral={"savak_maks_m3s": 10})
    with pytest.raises(CozumYok, match="Savak kapasitesi") as hata:
        planla(senaryo)
    assert sum(hata.value.tani.savak_asimi_m3s) == pytest.approx(168, rel=1e-5)


def test_buyuk_rezervuarda_tam_sinirda_plan_bulunur(ornek):
    # Toplam giriş toplam can suyuna eşit: tek çözüm hiç üretmemek ve başlangıç hacmine dönmek
    senaryo = ornek(
        rezervuar={"min_hm3": 19950, "maks_hm3": 20050, "baslangic_hm3": 20000},
        giris_m3s=(29.0, 9.3, 26.6, 4.6, 23.4, 2.5),
        can_suyu_m3s=(2.5, 4.6, 29.0, 23.4, 26.6, 9.3),
        fiyat_tl_mwh=(100,) * 6,
    )
    s = planla(senaryo)
    assert s.enerji_mwh == pytest.approx(0, abs=1e-3)
    assert s.son_hacim_hm3 == pytest.approx(20000, abs=1e-6)


def test_cok_kucuk_rezervuarda_sonraki_amac_cokmez(ornek):
    # 1 m3/s gelir, bir saat, türbin en çok 1: tek adımda k x 1000, k = 9,81 x 118 x 0,7 / 1000
    s = planla(
        ornek(
            santral={
                "net_dusu_m": 118,
                "verim": 0.7,
                "turbin_maks_m3s": 1,
                "savak_maks_m3s": 2,
                "can_suyu_yolu": "turbin",
            },
            rezervuar={
                "min_hm3": 0.0036,
                "maks_hm3": 0.018,
                "baslangic_hm3": 0.0144,
                "son_min_hm3": 0.0108,
            },
            giris_m3s=(0,),
            can_suyu_m3s=(1,),
            fiyat_tl_mwh=(1000,),
        )
    )
    assert s.gelir_tl == pytest.approx(9.81 * 118 * 0.7, **YAKIN)


def test_savak_asimi_saatlere_yayilir(ornek):
    # Her saat 17 savaklanmalı, kapasite 10: en küçük tepe değeri 7
    senaryo = ornek(giris_m3s=80, rezervuar={"baslangic_hm3": 8}, santral={"savak_maks_m3s": 10})
    assert max(tani_koy(senaryo).savak_asimi_m3s) == pytest.approx(7, rel=1e-5)


def test_bir_metrekupten_kucuk_eksik_de_soylenir(ornek):
    senaryo = ornek(giris_m3s=0, can_suyu_m3s=0, rezervuar={"son_min_hm3": 5 + 5e-7})
    with pytest.raises(CozumYok, match="0.50 m3 eksik"):
        planla(senaryo)
