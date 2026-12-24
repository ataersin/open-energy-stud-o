import socketserver
import struct
import threading
from typing import ClassVar

import pytest

from hesplan.denetim import SenaryoHatasi
from hesplan.uygulama import olcum


class _Cihaz(socketserver.BaseRequestHandler):
    """Modbus belgesindeki örnek: 107-109. kayıtlar 555, 0, 100. 200: 3,14 (float), 300: hata."""

    kayit: ClassVar[dict] = {107: 555, 108: 0, 109: 100, 110: 0xFFFE}
    kayit |= dict(zip((200, 201), struct.unpack(">HH", bytes.fromhex("4048f5c3")), strict=True))

    def handle(self):
        while len(b := self.request.recv(12)) == 12:
            self.server.gelen.append(b)
            sira, _, _, birim, islev, ilk, adet = struct.unpack(">HHHBBHH", b)
            if ilk == 300:
                g = bytes([islev | 0x80, 2])
            else:
                g = bytes([islev, 2 * adet])
                g += struct.pack(f">{adet}H", *(self.kayit[ilk + i] for i in range(adet)))
            self.request.sendall(struct.pack(">HHHB", sira, 0, len(g) + 1, birim) + g)


@pytest.fixture
def cihaz():
    s = socketserver.ThreadingTCPServer(("127.0.0.1", 0), _Cihaz)
    s.daemon_threads, s.gelen = True, []
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield s
    s.shutdown()
    s.server_close()


def test_istek_belgedeki_ornekle_ayni():
    # Modbus belgesi: 03 00 6B 00 03, önünde TCP başlığı
    assert olcum.istek(1, 1, 3, 107, 3) == bytes.fromhex("000100000006 01 03 006B 0003")
    with pytest.raises(SenaryoHatasi):
        olcum.istek(1, 1, 6, 107, 1)  # yazma işlevi gönderilemez


def test_modbus_okuma(cihaz):
    s = {
        "a": {"no": 107, "bicim": "uint16", "carpan": 0.1, "ekle": 2.0},
        "b": {"no": 110, "bicim": "int16", "tur": "input"},
        "c": {"no": 200, "bicim": "float32"},
        "d": {"no": 300, "bicim": "int16"},
    }
    g = {"kaynak": "modbus", "adres": "127.0.0.1", "port": cihaz.server_address[1], "sinyaller": s}
    r = olcum.oku(g)
    assert r["deger"] == pytest.approx({"a": 57.5, "b": -2, "c": 3.14})
    assert r["hata"] == {"d": "kayıt numarası yok"}
    assert {b[7] for b in cihaz.gelen} == {3, 4}


def test_kelime_sirasi():
    assert olcum.coz(bytes.fromhex("f5c34048"), "float32", True) == pytest.approx(3.14)


def test_baglanti_yoksa_acik_hata():
    with pytest.raises(SenaryoHatasi, match="bağlanılamadı|yanıt vermedi"):
        olcum.oku(
            {"kaynak": "modbus", "adres": "127.0.0.1", "port": 1, "sinyaller": {"a": {"no": 1}}}
        )


def test_csv_son_tamamlanmis_satir(tmp_path):
    d = tmp_path / "scada.csv"
    d.write_bytes(
        "Zaman;Göl kotu;Güç\n10:00;1.045,25;12,5\n10:01;1.045,30;13\n10:02;1.0".encode("cp1254")
    )
    g = {"kaynak": "dosya", "dosya": str(d)}
    g["sinyaller"] = {"kot": {"sutun": "Göl kotu"}, "guc": {"sutun": "Güç"}, "x": {"sutun": "Yok"}}
    r = olcum.oku(g)
    assert r["deger"] == pytest.approx({"kot": 1045.30, "guc": 13})
    assert r["hata"] == {"x": "bu adda sütun yok"}


def test_buyuk_dosyanin_sonu(tmp_path):
    d = tmp_path / "s.csv"
    d.write_text("t,q\n" + "".join(f"{i},{i / 2}\n" for i in range(60_000)))
    r = olcum.oku({"kaynak": "dosya", "dosya": str(d), "sinyaller": {"q": {"sutun": "q"}}})
    assert r["deger"]["q"] == 59_999 / 2


def test_baska_dosya_turu_okunmaz(tmp_path):
    with pytest.raises(SenaryoHatasi):
        olcum.oku({"kaynak": "dosya", "dosya": str(tmp_path / "a.json"), "sinyaller": {"q": {}}})


# 31.03.2026 20:58:00 UTC = 23:58 Türkiye; 1.1.1970'ten 20.543 gün 75.480 saniye sonra
ANI = 20_543 * 86_400 + 75_480


@pytest.mark.parametrize(
    ("metin", "dilim"),
    [
        ("31.03.2026 23:58", "tr"),
        ("31/03/2026 23:58:00", "tr"),
        ("2026-03-31T23:58:00.000", "tr"),
        ("2026-03-31 20:58", "utc"),
        ("2026-03-31T20:58:00Z", "tr"),  # yazıdaki dilim seçilenden önce gelir
        ("2026-03-31T23:58+03:00", "utc"),
        ("2026-03-31T16:58-04:00", "tr"),
    ],
)
def test_zaman_sutunu(metin, dilim):
    assert olcum.zaman_oku(metin, dilim) == ANI


@pytest.mark.parametrize(
    "metin",
    ["23:58", "31.03.2026", "03/31/2026 10:00", "31.02.2026 10:00", ""]
    + [f"2026-03-31T20:58{x}" for x in ("+02:60", "-00:99", "+24:00", "+3")],
)
def test_eksik_veya_yanlis_zaman_tahmin_edilmez(metin):
    with pytest.raises(SenaryoHatasi, match="zamanı"):
        olcum.zaman_oku(metin)


def test_dosyada_zaman_ve_kalite(tmp_path):
    d = tmp_path / "s.csv"
    d.write_text("Tarih;Saat;q;Kalite\n31.03.2026;23:58;7,5;iyi\n", encoding="utf-8")
    g = {"kaynak": "dosya", "dosya": str(d), "sinyaller": {"q": {"sutun": "q"}}}
    r = olcum.oku(g)
    assert (r["zaman_kaynagi"], r["zaman"]) == ("dosya", d.stat().st_mtime)
    g |= {"zaman_sutunu": "Tarih + Saat", "kalite_sutunu": "Kalite"}
    r = olcum.oku(g)
    assert (r["zaman_kaynagi"], r["zaman"], r["kalite"]) == ("sutun", ANI, "iyi")
    with pytest.raises(SenaryoHatasi, match="iyi saymıyor"):
        olcum.oku(g | {"kalite_iyi": "GOOD"})
    with pytest.raises(SenaryoHatasi, match="'Zaman' adında sütun yok"):
        olcum.oku(g | {"zaman_sutunu": "Zaman"})
