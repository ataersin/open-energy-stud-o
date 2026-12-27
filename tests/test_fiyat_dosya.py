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


def ileri_piyasa(gun=200, bozuk=False):
    """`saatlik_piyasa`nın aynısı, ama rüzgâr yedi gün önceden biliniyor (veya bozuksa uydurma)."""
    v, s, _ = saatlik_piyasa(gun, 7)
    tam = np.array(s["ruzgar"]["degerler"]).reshape(-1, 24)
    uzak = np.random.default_rng(8).uniform(1000, 12000, (gun + 7, 1)) + np.zeros(24)
    erken = [tam if k == 0 or not bozuk else uzak for k in range(7)]
    for d in s.values():
        d["degerler"] = d["degerler"][: 24 * (gun + 1)]
    s["ruzgar"]["erken"] = {
        "ilk_gun": s["ruzgar"]["ilk_gun"],
        "degerler": [
            [x if i <= gun + k else None for i, satir in enumerate(e.tolist()) for x in satir]
            for k, e in enumerate(erken)
        ],
    }
    return v | {"saatlik": s}


def test_yedi_gunluk_ruzgar_ileri_gunleri_duzeltir():
    g = gecmis_kur(ileri_piyasa())
    kesimler = range(120, 193, 8)

    def hata(ad):
        t = [fiyat.YONTEMLER[ad][1](fiyat._kes(g, k), 7) - g.fiyat[k : k + 7] for k in kesimler]
        return np.abs(t).mean(axis=(0, 2))

    yalniz_yarin, ileri = hata("birlesim"), hata("ileri")
    assert ileri[0] == pytest.approx(yalniz_yarin[0])  # yarın için bir şey değişmez
    # Rüzgâr 1000-12000 arasında eş olasılıklı: bilinmezse ortalama sapma 0,05 x 2750 = 137. Bilinirse geriye
    # yükün günlük oynaması (0,05 x 800 x 0,8 = 32) ve gürültü kalır
    assert yalniz_yarin[1:].mean() > 120 and ileri[1:].mean() < 60
    r = tahmin_et(g, 7)
    assert r["ileri"]["secildi"] and r["ileri"]["mae"] < 0.7 * r["ileri"]["onsuz"]
    assert r["ileri"]["gelir"] > r["ileri"]["gelir_onsuz"]
    assert set(r["kullanilan_ek"]) == {"yuk", "ruzgar"}
    assert tahmin_et(g, 1)["ileri"] is None


def test_ise_yaramayan_ileri_veri_kullanilmaz():
    r = tahmin_et(gecmis_kur(ileri_piyasa(bozuk=True)), 7)
    assert not r["ileri"]["secildi"] and r["ileri"]["mae"] > r["ileri"]["onsuz"]


def test_denemede_o_gun_bilinmeyen_ileri_veri_gorulmez():
    g = gecmis_kur(ileri_piyasa())
    once = fiyat.ileri_birlesim(fiyat._kes(g, 150), 7)
    # 150. günde bilinmeyen her şey bozulur: yarından sonrasının bir gün önceki hâli ve daha geç yapılan tahminler
    for d in g.saatlik.values():
        d[151:] = 1e6
    for k, x in enumerate(g.erken["ruzgar"]):
        x[151 + k :] = 1e6
    np.testing.assert_allclose(fiyat.ileri_birlesim(fiyat._kes(g, 150), 7), once)


def test_uzak_gun_ayari_kesitten_sonrasini_gormez():
    """100 gün, uzak tahmin 0, 2, 0, 2...: hedef ilk 51 gün hep 100, sonra tahminle aynı yönde 0, 200, 0, 200...
    50. günde (yarın dahil 51 gün bilinir) eğim 0'dır, 2 tahmini 100 eder. Bütün günlerle eğim yaklaşık
    100 x 50/100 = 50 olur, aynı tahmin 150 eder."""
    x = np.tile([0.0, 2.0], 54)[:, None] + np.zeros(24)
    y = np.r_[np.full(51, 100.0), np.tile([200.0, 0.0], 25)][:, None] + np.zeros(24)
    g = fiyat.Gecmis(
        datetime(2025, 1, 1, tzinfo=TR),
        np.full((100, 24), 50.0),
        saatlik={"ruzgar": y},
        erken={"ruzgar": np.array([x] * 7)},
    )
    u = fiyat._ileri_veri(fiyat._kes(g, 50), 7)["ruzgar"]
    np.testing.assert_allclose(u[51:57], 100)
    np.testing.assert_allclose(fiyat._ileri_veri(g, 7)["ruzgar"][101], 150, atol=2)
    y[51:] = 9999  # sonradan öğrenilenler değişse de o günün verisi değişmez
    np.testing.assert_array_equal(fiyat._ileri_veri(fiyat._kes(g, 50), 7)["ruzgar"], u)
    # 41 ortak günle ayar yapılamaz: uzak günler bilinmiyor sayılır ve eksik diye bildirilir
    kisa = fiyat._kes(g, 40)
    assert np.isnan(fiyat._ileri_veri(kisa, 7)["ruzgar"][41:]).all()
    assert fiyat._arsiv_eksik(kisa, 7) == ["ruzgar"] and fiyat._arsiv_eksik(kisa, 1) == []
    assert fiyat._arsiv_eksik(fiyat._kes(g, 41), 7) == []


def test_ileri_yuk_gecen_haftadan_uzatilir():
    # Hafta içi 100, hafta sonu 60; ikinci hafta %10 fazla. 5 Ocak 2026 pazartesidir
    hafta = np.array([100, 100, 100, 100, 100, 60, 60.0])
    x = np.r_[hafta, 1.1 * hafta][:, None] + np.zeros(24)
    u = fiyat._yuk_uzat(x, datetime(2026, 1, 5, tzinfo=TR), 23)
    np.testing.assert_allclose(u[14:21, 0], 1.21 * hafta)
    assert np.isnan(u[21:]).all()  # yedi günden sonrası bilinmiyor
    # 20 Mart 2026 ramazan bayramı: o gün ve geçen haftası bayram olan gün uzatılmaz
    u = fiyat._yuk_uzat(x, datetime(2026, 3, 2, tzinfo=TR), 21)
    assert np.isnan(u[18]).all() and np.isfinite(u[14:17]).all()


def test_pahali_saat_geliri():
    # İki gün, günde 8 saat: gerçek 16 pahalı saat 100, öbürleri 50. Tahmin 4 saati kaçırır
    gercek = np.full((1, 2, 24), 50.0)
    gercek[0, :, :8] = 100
    tahmin = gercek.copy()
    tahmin[0, 0, :4], tahmin[0, 0, 20:] = 0, 200
    assert fiyat._pahali_gelir(gercek, gercek - tahmin) == pytest.approx((12 * 100 + 4 * 50) / 1600)


def test_pahali_saat_geliri_gun_gun_olculur(monkeypatch):
    """Gerçek: 1. gün hep 100; 2. gün 8 saat 90, kalanı 10. En iyi günde 8 saatle 800 + 720 = 1520.
    Kötü tahmin 2. günün son 8 saatini seçer: 800 + 80 = 880. İki günün en pahalı 16 saati seçilseydi fark
    görünmezdi."""
    gercek = np.array([[100.0] * 24, [90.0] * 8 + [10.0] * 16])
    kotu = np.array([[100.0] * 24, [0.0] * 8 + [10.0] * 8 + [95.0] * 8])
    assert fiyat._pahali_gelir(gercek[None], (gercek - kotu)[None]) == pytest.approx(880 / 1520)
    assert fiyat._pahali_gelir(gercek[None], 0 * gercek[None]) == 1

    # Ortalamada daha az yanılan ama pahalı saatleri kaçıran ileri yöntem elenir
    g = gecmis_kur(ileri_piyasa())
    g.fiyat[:] = [90.0] * 8 + [10.0] * 16
    kaydirilmis = np.tile([70.0] * 8 + [10.0] * 8 + [75.0] * 8, (7, 1))  # ortalama sapma 28,3
    dogru_sira = np.tile([190.0] * 8 + [110.0] * 16, (7, 1))  # ortalama sapma 100, sıra doğru
    for ad in fiyat.YONTEMLER:
        t = kaydirilmis if ad == "ileri" else dogru_sira
        monkeypatch.setitem(fiyat.YONTEMLER, ad, (ad, lambda g, gun, t=t: t[:gun]))
    r = tahmin_et(g, 7)
    assert r["ileri"]["mae"] < r["ileri"]["onsuz"] and not r["ileri"]["secildi"]
    assert r["ileri"]["gelir"] == pytest.approx(80 / 720) and r["ileri"]["gelir_onsuz"] == 1
