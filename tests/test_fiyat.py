from dataclasses import replace
from datetime import datetime, timedelta

import numpy as np
import pytest

from hesplan import fiyat
from hesplan.fiyat import TR, Gecmis, gecmis_kur, metinden, tahmin_et
from hesplan.kaskat import Kaskat
from hesplan.senaryo import SenaryoHatasi

PAZARTESI = datetime(2026, 1, 5, tzinfo=TR)


def gunluk(degerler):
    """Her günü tek fiyat olan geçmiş; ilk gün pazartesi."""
    return Gecmis(PAZARTESI, np.repeat(np.array(degerler, float)[:, None], 24, axis=1))


def test_tarihli_metin_okunur():
    satir = ["Tarih;Saat;PTF (TL/MWh);PTF (USD/MWh)"]
    satir += [f"0{1 + i // 24}.03.2026;{i % 24:02d}:00;1.{i:03d},50;30,1" for i in range(48)]
    v = metinden("\n".join(satir))
    assert v["ilk_gun"] == "2026-03-01T00:00+03:00"
    assert v["fiyat_tl_mwh"] == [1000.5 + i for i in range(48)]


def test_iso_tarih_ve_eksik_saat():
    satir = [f"2026-03-01T{i:02d}:00:00+03:00\t{100 * i}" for i in range(24) if i != 5]
    v = metinden("\n".join(satir))
    assert v["fiyat_tl_mwh"][5] == 500
    assert "1 eksik saat" in v["notlar"][0]


def test_yalniz_fiyat_baslangic_ister():
    metin = "PTF\n" + "\n".join(["2.500,75"] * 30)
    with pytest.raises(SenaryoHatasi, match="tarihini"):
        metinden(metin)
    v = metinden(metin, "2026-02-01")
    assert v["fiyat_tl_mwh"] == [2500.75] * 24
    assert "Son gün" in v["notlar"][0]


@pytest.mark.parametrize(
    ("metin", "mesaj"),
    [
        ("01.03.2026 00:00 5\n01.03.2026 00:00 6", "iki kez"),
        ("01.03.2026 00:00 5\n01.03.2026 09:00 6", "boşluk"),
        ("01.03.2026 00:00 5\n01.03.2026 01:00 yok", "2. satır"),
        ("", "fiyat yok"),
    ],
)
def test_hatali_metin(metin, mesaj):
    with pytest.raises(SenaryoHatasi, match=mesaj):
        metinden(metin)


def test_benzer_gun_kurali():
    # Son gün pazar (7). Pazartesi geçen pazartesi (1), salı bir önceki tahmin (1),
    # cumartesi geçen cumartesi (6), pazar geçen pazar (7)
    t = fiyat.benzer_gun(gunluk([1, 2, 3, 4, 5, 6, 7]), 7)
    assert t[:, 0].tolist() == [1, 1, 1, 1, 1, 6, 7]


def test_haftalarin_ortalamasi():
    # Pazartesiler 10, 20, 30, 40: ortalama 25
    seri = [h * 10 + g for h in (1, 2, 3, 4) for g in range(7)]
    assert fiyat.haftalarin_ortalamasi(gunluk(seri), 2)[:, 3].tolist() == [25, 26]


def test_profil_gun_tipini_ayirir():
    # Hafta içi 100, cumartesi 80, pazar 50; tahmin pazartesiden başlar
    t = fiyat.mevsim_profili(gunluk([100] * 5 + [80, 50]), 7)
    assert t[:, 0].tolist() == [100] * 5 + [80, 50]


def test_regresyon_dogrusal_kurali_ogrenir():
    # Her gün bir öncekinin 0,5 katı + 500 + bilinen haftalık etki
    rng, p = np.random.default_rng(0), [1000.0]
    for _ in range(1, 400):
        p.append(0.5 * p[-1] + 500 + rng.normal(0, 100))
    t = fiyat.regresyon(gunluk(p), 1)[0, 0]
    assert t == pytest.approx(0.5 * p[-1] + 500, abs=40)


def test_tahmin_gelecegi_gormez():
    g = gecmis_kur(fiyat.sentetik_gecmis(120))
    bozuk = replace(g, fiyat=np.vstack([g.fiyat[:100], g.fiyat[100:] * 5]))
    for _, yontem in fiyat.YONTEMLER.values():
        np.testing.assert_array_equal(
            yontem(fiyat._kes(g, 100), 3), yontem(fiyat._kes(bozuk, 100), 3)
        )


def test_tahmin_hata_payi_ve_secim():
    g = gecmis_kur(fiyat.sentetik_gecmis())
    s = tahmin_et(g, 1)
    assert s["mae"] == min(x for _, x in s["yontemler"])
    assert len(s["tahmin"]) == 24
    assert all(a <= t <= b for a, t, b in zip(s["p10"], s["tahmin"], s["p90"], strict=True))
    assert datetime.fromisoformat(s["baslangic"]) == datetime(2025, 1, 1, tzinfo=TR) + timedelta(
        400
    )
    yil = tahmin_et(g, 365)
    assert len(yil["tahmin"]) == 8760 and yil["ortalamalar"]["birim"] == "Ay"


def test_sabit_fiyatta_hata_sifir():
    s = tahmin_et(gunluk([700] * 60), 7)
    assert s["mae"] == pytest.approx(0, abs=1e-6)
    assert s["p90"] == pytest.approx([700] * 168)


def test_kisa_gecmis_reddedilir():
    with pytest.raises(SenaryoHatasi, match="14 günlük"):
        tahmin_et(gunluk([1] * 13), 1)


def test_gerceklesme_orani(ornek):
    # Aynı gün tekrarlanınca tahmin kusursuzdur, oran 1 olur
    gun = np.array(ornek().fiyat_tl_mwh)
    kaskat = Kaskat("k", (ornek(),))
    tekrar = Gecmis(PAZARTESI, np.tile(gun, (30, 1)))
    assert fiyat.gerceklesme_orani(tekrar, kaskat)["oran"] == pytest.approx(1, abs=1e-6)
    oran = fiyat.gerceklesme_orani(gecmis_kur(fiyat.sentetik_gecmis(90)), kaskat)["oran"]
    assert 0.5 < oran < 1
