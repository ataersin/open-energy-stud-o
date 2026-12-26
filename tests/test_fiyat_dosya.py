"""EPİAŞ dosyalarını okuma, geçmişe ekleme ve saatlik yük, rüzgâr, güneş ile tahmin."""

import io
import zipfile
from datetime import datetime, timedelta

import numpy as np
import pytest

from hesplan import fiyat
from hesplan.denetim import SenaryoHatasi
from hesplan.fiyat import TR, dosyalardan, gecmis_kur, tahmin_et

BASLIK = "Tarih;Saat;PTF (USD/MWh);PTF (TL/MWh);PTF (EUR/MWh)"


def csv_yap(ilk, fiyatlar):
    t = datetime.fromisoformat(ilk)
    satir = [
        f"{t + timedelta(hours=i):%d.%m.%Y;%H:%M};50,1;{x};45,2" for i, x in enumerate(fiyatlar)
    ]
    return "\n".join([BASLIK, *satir]).encode("cp1254")


def xlsx_yap(satirlar):
    """Ortak metin, satır içi metin ve sayı hücreleri olan en küçük Excel dosyası."""
    ns = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
    ortak, govde = [], []
    for r, satir in enumerate(satirlar, 1):
        h = []
        for c, x in enumerate(satir):
            yer = f"{'ABCDEFG'[c]}{r}"
            if isinstance(x, str) and c % 2:
                h.append(f'<c r="{yer}" t="inlineStr"><is><t>{x}</t></is></c>')
            elif isinstance(x, str):
                ortak.append(x)
                h.append(f'<c r="{yer}" t="s"><v>{len(ortak) - 1}</v></c>')
            elif x is not None:
                h.append(f'<c r="{yer}"><v>{x!r}</v></c>')
        govde.append(f'<row r="{r}">{"".join(h)}</row>')
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr(
            "xl/worksheets/sheet1.xml",
            f"<worksheet {ns}><sheetData>{''.join(govde)}</sheetData></worksheet>",
        )
        z.writestr(
            "xl/sharedStrings.xml",
            f"<sst {ns}>{''.join(f'<si><t>{x}</t></si>' for x in ortak)}</sst>",
        )
    return b.getvalue()


def test_csv_tl_sutununu_secer():
    r = dosyalardan([("ptf.csv", csv_yap("2026-12-01", range(1000, 1048)))])
    assert r["ilk_gun"] == "2026-12-01T00:00+03:00"
    assert r["fiyat_tl_mwh"] == list(range(1000, 1048))


@pytest.mark.parametrize("tarih", ["yazı", "sayı", "tek sütun"])
def test_excel_okunur(tarih):
    # 46357 = 1 Aralık 2026 (Excel'in 30.12.1899'dan gün sayısı)
    satir = [["PTF raporu"], ["Tarih", "Saat", "PTF (TL/MWh)", "PTF (USD/MWh)"]]
    for i in range(24):
        if tarih == "yazı":
            satir.append(["01.12.2026", f"{i:02}:00", 2500.5 + i, 50.0])
        elif tarih == "sayı":
            satir.append([46357, i / 24, 2500.5 + i, 50.0])
        else:
            satir.append([46357 + i / 24, None, 2500.5 + i, 50.0])
    r = dosyalardan([("ptf.xlsx", xlsx_yap(satir))])
    assert r["ilk_gun"] == "2026-12-01T00:00+03:00"
    assert r["fiyat_tl_mwh"] == [2500.5 + i for i in range(24)]


def test_yeni_dosya_gecmise_eklenir():
    a = dosyalardan([("a.csv", csv_yap("2026-12-01", [100] * 48))])
    b = dosyalardan([("b.csv", csv_yap("2026-12-02", [200] * 48))], a)
    assert b["fiyat_tl_mwh"] == [100] * 24 + [200] * 48
    assert "1 gün eklendi" in b["notlar"][0]
    with pytest.raises(SenaryoHatasi, match="boşluk"):
        dosyalardan([("c.csv", csv_yap("2026-12-09", [1] * 24))], a)
    # Uydurma geçmişin üstüne gerçek dosya eklenmez, yerine geçer
    assert (
        len(
            dosyalardan([("a.csv", csv_yap("2026-12-01", [1] * 24))], a | {"sentetik": True})[
                "fiyat_tl_mwh"
            ]
        )
        == 24
    )


def test_saatlik_veri_eklenir():
    a = dosyalardan([("a.csv", csv_yap("2026-12-01", [100] * 48))])
    satir = ["Tarih\tSaat\tRüzgar\tGüneş\tYük Tahmin Planı (MWh)"]
    satir += [
        f"0{g}.12.2026\t{s:02}:00\t{5000 + s}\t0\t40.123,5" for g in (1, 2, 3) for s in range(24)
    ]
    r = dosyalardan([("yuk.txt", "\n".join(satir).encode())], a)
    assert "fiyat_tl_mwh" not in r and set(r["saatlik"]) == {"yuk", "ruzgar", "gunes"}
    assert r["saatlik"]["ruzgar"]["degerler"][25] == 5001
    assert r["saatlik"]["yuk"]["degerler"][0] == 40123.5
    with pytest.raises(SenaryoHatasi, match="Önce PTF"):
        dosyalardan([("yuk.txt", "\n".join(satir).encode())])


@pytest.mark.parametrize("veri", [b"PK\x03\x04bozuk", b"\xd0\xcf\x11\xe0eski", b"bos"])
def test_bozuk_dosya(veri):
    with pytest.raises(SenaryoHatasi):
        dosyalardan([("x", veri)])


def saatlik_piyasa(gun=200, ek=1):
    """Fiyat = 1000 + 0,05 x (yük - rüzgâr) + küçük gürültü; rüzgâr dünden bilinemez."""
    rng = np.random.default_rng(3)
    yuk = 30_000 + 5000 * np.sin(np.arange(24) / 24 * 2 * np.pi) + rng.normal(0, 800, (gun + ek, 1))
    ruzgar = rng.uniform(1000, 12000, (gun + ek, 1)) + rng.normal(0, 300, (gun + ek, 24))
    f = 1000 + 0.05 * (yuk - ruzgar) + rng.normal(0, 10, (gun + ek, 24))
    ilk = datetime(2026, 1, 1, tzinfo=TR).isoformat()
    v = {"ilk_gun": ilk, "fiyat_tl_mwh": f[:gun].ravel().tolist()}
    s = {
        k: {"ilk_gun": ilk, "degerler": x.ravel().tolist()}
        for k, x in (("yuk", yuk + np.zeros(24)), ("ruzgar", ruzgar))
    }
    return v, s, f[gun:]


def test_ruzgar_ve_yuk_ogrenilir():
    v, s, gercek = saatlik_piyasa()
    kor, goren = gecmis_kur(v), gecmis_kur(v | {"saatlik": s})
    assert goren.bilinen_gun == 1
    for ad in ("kapsamli", "butun_saatler", "birlesim"):
        yontem = fiyat.YONTEMLER[ad][1]
        hata = [np.abs(yontem(g, 1) - gercek).mean() for g in (kor, goren)]
        assert hata[1] < 45, ad  # gürültü 10; rüzgâr bilinmezse sapma 0,05 x 3200 = 160
    a, b = (tahmin_et(g, 1)["mae"] for g in (kor, goren))
    assert b < 0.35 * a


def test_saatlik_veri_gelecegi_sizdirmaz():
    """Yarının verisi varsa yalnız yarın kullanılır; denemeler de öyle yapılır."""
    v, s, _ = saatlik_piyasa()
    g = gecmis_kur(v | {"saatlik": s})
    k = fiyat._kes(g, 150)
    assert len(k.fiyat) == 150 and all(len(x) == 151 for x in k.saatlik.values())
    # Yarının verisi yoksa saatlik veri hiç kullanılmaz
    eksik = {ad: x | {"degerler": x["degerler"][: 24 * 200]} for ad, x in s.items()}
    e = gecmis_kur(v | {"saatlik": eksik})
    assert e.bilinen_gun == 0
    np.testing.assert_allclose(fiyat.birlesim(e, 3), fiyat.birlesim(gecmis_kur(v), 3))


def test_butun_saatler_dogrusal_kurali_ogrenir():
    """Yarının 5'i dünün 20'sine bağlıysa yalnız bütün saatleri gören model yakalar."""
    rng = np.random.default_rng(5)
    f = rng.uniform(800, 1200, (300, 24))
    f[1:, 5] = f[:-1, 20]
    g = fiyat.Gecmis(datetime(2026, 1, 1, tzinfo=TR), f)
    hata = np.mean(
        [abs(fiyat.butun_saatler(fiyat._kes(g, k), 1)[0, 5] - f[k, 5]) for k in range(280, 300)]
    )
    assert hata < 60  # öğrenmeyen tahminin beklenen hatası 100; ceza yüzünden sıfıra inmez


def test_olculer_elle():
    gercek = np.zeros((1, 1, 24)) + 100
    gercek[0, 0, :8] = 200
    hata = np.zeros((1, 1, 24)) + 10
    o = fiyat._olculer(gercek, hata, 2 * hata)
    assert o["mae"] == 10 and o["rmse"] == 10 and o["sapma"] == -10 and o["goreli"] == 0.5
    assert o["mape"] == pytest.approx((8 * 0.05 + 16 * 0.1) / 24)
    assert o["pahali_saat"] == 1


def test_dosya_ilk_fiyatin_isaretini_yalniz_o_gunun_tamamiyla_kaldirir():
    eski = dosyalardan([("a.csv", csv_yap("2026-12-01", [100] * 48))]) | {"on_gun": "2026-12-02"}
    for ilk, saat, isaret in (
        ("2026-12-01", 24, "2026-12-02"),
        ("2026-12-02", 23, "2026-12-02"),
        ("2026-12-02", 24, None),
    ):
        r = dosyalardan([("b.csv", csv_yap(ilk, [90] * saat))], eski)
        assert r["on_gun"] == isaret, (ilk, saat)
