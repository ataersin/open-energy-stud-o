import json
import shutil
from pathlib import Path

import pytest

from hesplan.senaryo import SenaryoHatasi, senaryo_oku

ORNEKLER = Path(__file__).parent.parent / "ornekler"


@pytest.fixture
def dosya(tmp_path):
    """Örneği kopyalar; JSON alanını veya CSV metnini değiştirmeye yarar."""
    for ad in ("tek_santral.json", "tek_santral.csv"):
        shutil.copy(ORNEKLER / ad, tmp_path / ad)
    yol = tmp_path / "tek_santral.json"

    def degistir(bolum=None, csv=None, **alanlar):
        veri = json.loads(yol.read_text(encoding="utf-8"))
        (veri[bolum] if bolum else veri).update(alanlar)
        yol.write_text(json.dumps(veri), encoding="utf-8")
        if csv:
            seri = tmp_path / "tek_santral.csv"
            seri.write_text(csv(seri.read_text(encoding="utf-8")), encoding="utf-8")
        return yol

    return degistir


def test_ornek_okunur():
    s = senaryo_oku(ORNEKLER / "tek_santral.json")
    assert s.adim_sayisi == 24
    assert s.giris_m3s == (30,) * 24
    assert sum(s.fiyat_tl_mwh) == 12 * 1000 + 8 * 3000 + 4 * 4000
    assert s.rezervuar.son_min_hm3 == 5
    assert s.zamanlar[23].isoformat() == "2026-01-01T23:00:00+03:00"


def test_turkce_excel_csv(dosya):
    yol = dosya(csv=lambda m: m.replace(",", ";").replace(";30;3;", ";30,5;3;"))
    assert senaryo_oku(yol).giris_m3s == (30.5,) * 24


def test_on_bes_dakikalik_adim(dosya):
    satirlar = [f"2026-01-01T00:{d:02d}+03:00,30,3,1000" for d in (0, 15, 30, 45)]
    yol = dosya(adim_saat=0.25, csv=lambda m: "\n".join([m.splitlines()[0], *satirlar]))
    s = senaryo_oku(yol)
    assert s.adim_sayisi == 4
    assert s.hm3_carpani == pytest.approx(0.0009)


@pytest.mark.parametrize(
    ("bolum", "alanlar", "mesaj"),
    [
        ("santral", {"verim": 90}, "0.90"),
        ("santral", {"verim": "0,9"}, "sayı"),
        ("santral", {"net_dusu_cm": 8000}, "bilinmeyen alan: net_dusu_cm"),
        ("santral", {"can_suyu_yolu": "yok"}, "can_suyu_yolu"),
        ("santral", {"savak_maks_m3s": -1}, "savak_maks_m3s"),
        ("rezervuar", {"baslangic_hm3": 9}, "baslangic_hm3"),
        ("rezervuar", {"son_min_hm3": 1}, "son_min_hm3"),
        ("rezervuar", {"min_hm3": 10}, "min_hm3"),
        (None, {"adim_saat": 0}, "adim_saat"),
        (None, {"adim_saat": "1"}, "adim_saat"),
        (None, {"baslangic": "2026-01-01T00:00"}, r"\+03:00"),
        (None, {"seri_dosyasi": "yok.csv"}, "bulunamadı"),
    ],
)
def test_hatali_alan_anlasilir_mesaj_verir(dosya, bolum, alanlar, mesaj):
    with pytest.raises(SenaryoHatasi, match=mesaj):
        senaryo_oku(dosya(bolum, **alanlar))


@pytest.mark.parametrize(
    ("csv", "mesaj"),
    [
        (lambda m: "\n".join(m.splitlines()[:5] + m.splitlines()[6:]), "6. satır.*Eksik"),
        (lambda m: m.replace("giris_m3s", "giris_m3sa"), "sütunları"),
        (lambda m: m.replace(",30,", ",,", 1), "2. satır, giris_m3s"),
        (lambda m: m.replace(",30,", ",-30,", 1), "negatif"),
        (lambda m: m.replace(",30,", ",nan,", 1), "sayı"),
        (lambda m: m.replace(",", ";").replace(";1000", ";1.000"), "belirsiz"),
        (lambda m: m.replace(",3,1000", ",3,1000,5", 1), "sütun sayısı"),
        (lambda m: m.splitlines()[0], "boş"),
    ],
)
def test_hatali_seri_anlasilir_mesaj_verir(dosya, csv, mesaj):
    with pytest.raises(SenaryoHatasi, match=mesaj):
        senaryo_oku(dosya(csv=csv))
