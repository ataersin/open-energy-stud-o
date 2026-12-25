"""Ekranlardan toplanan içeriği kapaklı ve içindekilerli PDF'e ve Excel çalışma kitabına yazar.

Kurallar: docs/kararlar/0048-belge-veri-ve-grafik.md
"""

import base64
import binascii
import io
import re
from pathlib import Path
from xml.sax.saxutils import escape

from hesplan.denetim import SenaryoHatasi

EN_COK_PDF_SATIRI = 200  # uzun saatlik tablolar PDF'te kısaltılır, tamamı Excel'dedir
MAVI, ACIK, CIZGI, SOLUK = "#1f5a96", "#eef2f6", "#c9d1da", "#5b6770"
BICIMLER = ("pdf", "xlsx")
_SAYI = re.compile(r"([-+−]?)(%?)([-+−]?)(\d{1,3}(?:\.\d{3})+|\d+)(,\d+)?")


def sayiya(metin) -> tuple[float, str] | None:
    """Ekranda Türkçe yazılmış sayı ("1.234,5", "%12,3", "-4") ve Excel biçimi; sayı değilse None."""
    if isinstance(metin, bool) or metin is None:
        return None
    if isinstance(metin, (int, float)):
        return float(metin), "General"
    m = _SAYI.fullmatch(metin.strip())
    if not m or (m[1] and m[3]):
        return None
    ondalik = len(m[5]) - 1 if m[5] else 0
    deger = float(m[4].replace(".", "") + (m[5] or "").replace(",", "."))
    if (m[1] or m[3]) in ("-", "−"):
        deger = -deger
    bicim = "0" + ("." + "0" * ondalik if ondalik else "")
    if m[2]:
        return deger / 100, bicim + "%"
    return deger, "#,##" + bicim


def yaz(belge: dict, bicimler: list[str], klasor: Path, ad: str) -> list[Path]:
    if not bicimler or any(b not in BICIMLER for b in bicimler):
        raise SenaryoHatasi("Rapor biçimi geçersiz")
    if not belge.get("bolumler"):
        raise SenaryoHatasi("Raporda en az bir bölüm olmalı")
    yollar = []
    for b in bicimler:
        yol = klasor / f"{ad}.{b}"
        veri = pdf(belge) if b == "pdf" else xlsx(belge)
        try:
            yol.write_bytes(veri)
        except PermissionError:
            raise SenaryoHatasi(f"{yol.name} başka bir programda açık. Kapatıp deneyin") from None
        yollar.append(yol)
    return yollar


def _resim(parca: dict) -> bytes:
    try:
        veri = base64.b64decode(parca["veri"], validate=True)
    except (binascii.Error, ValueError):
        veri = b""
    if not veri.startswith(b"\x89PNG"):
        raise SenaryoHatasi("Grafik resmi okunamadı")
    return veri


# ---- PDF ----
def _yazilar() -> None:
    from reportlab import rl_config
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont

    if "Hes" in pdfmetrics.getRegisteredFontNames():
        return
    rl_config.warnOnMissingFontGlyphs = 0
    for ad, dosya in (("Hes", "Vera"), ("Hes-Kalin", "VeraBd")):  # Türkçe harfleri olan açık yazı
        pdfmetrics.registerFont(TTFont(ad, f"{dosya}.ttf"))
    pdfmetrics.registerFontFamily("Hes", normal="Hes", bold="Hes-Kalin", italic="Hes")


# Yazı tipinde olmayan işaretler
_ISARET = str.maketrans({"₺": "TL", "→": "-", "✓": "+", "✕": "x", "▲": "", "▼": "", "\u2009": " "})


def _m(metin) -> str:
    return escape(str(metin).translate(_ISARET))


def pdf(belge: dict) -> bytes:
    from reportlab.lib.colors import HexColor, white
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import (
        BaseDocTemplate,
        Frame,
        Image,
        KeepTogether,
        NextPageTemplate,
        PageBreak,
        PageTemplate,
        Paragraph,
        Spacer,
        Table,
        TableStyle,
    )
    from reportlab.platypus.tableofcontents import TableOfContents

    _yazilar()
    en, boy = A4
    kenar = 18 * mm
    genislik = en - 2 * kenar

    def bicim(ad, boyut=9, **ek):
        ek = {"fontName": "Hes", "leading": boyut * 1.4, "textColor": HexColor("#1b242c")} | ek
        return ParagraphStyle(ad, fontSize=boyut, **ek)

    metin = bicim("metin", spaceAfter=4)
    notu = bicim("not", 8, textColor=HexColor(SOLUK), spaceAfter=4)
    uyari = bicim("uyari", 8.5, backColor=HexColor("#fdf3dc"), borderPadding=4, spaceBefore=4)
    uyari.spaceAfter = 8
    h1 = bicim("h1", 15, fontName="Hes-Kalin", textColor=HexColor(MAVI), spaceAfter=8)
    h2 = bicim("h2", 10.5, fontName="Hes-Kalin", spaceBefore=8, spaceAfter=4, keepWithNext=1)

    class Belge(BaseDocTemplate):
        def afterFlowable(self, f):
            duzey = getattr(f, "duzey", None)
            if duzey is not None:
                anahtar = f"b{f.sira}"
                self.canv.bookmarkPage(anahtar)
                self.canv.addOutlineEntry(f.duz, anahtar, duzey, closed=duzey == 0)
                self.notify("TOCEntry", (duzey, escape(f.duz), self.page, anahtar))

    def kapak(c, d):
        c.setFillColor(HexColor(MAVI))
        c.rect(0, boy - 62 * mm, en, 62 * mm, stroke=0, fill=1)
        c.setFillColor(white)
        c.setFont("Hes", 10)
        c.drawString(kenar, boy - 20 * mm, "HES Planlayıcı")
        c.setFillColor(HexColor(SOLUK))
        c.setFont("Hes", 7.5)
        c.drawString(
            kenar, 14 * mm, "Araştırma ve eğitim içindir; onaylı mühendislik projesi değildir."
        )

    def sayfa(c, d):
        c.setStrokeColor(HexColor(CIZGI))
        c.setLineWidth(0.5)
        c.line(kenar, boy - 14 * mm, en - kenar, boy - 14 * mm)
        c.line(kenar, 13 * mm, en - kenar, 13 * mm)
        c.setFillColor(HexColor(SOLUK))
        c.setFont("Hes", 7.5)
        c.drawString(kenar, boy - 12 * mm, str(belge["baslik"]).translate(_ISARET)[:90])
        c.drawRightString(en - kenar, boy - 12 * mm, str(belge.get("tarih", "")))
        c.drawString(kenar, 9 * mm, "HES Planlayıcı. Araştırma ve eğitim içindir.")
        c.drawRightString(en - kenar, 9 * mm, f"Sayfa {d.page}")

    cikti = io.BytesIO()
    d = Belge(
        cikti,
        pagesize=A4,
        title=str(belge["baslik"]),
        author=str(belge.get("hazirlayan") or "HES Planlayıcı"),
        subject="Hidroelektrik santral raporu",
    )
    govde = Frame(kenar, 16 * mm, genislik, boy - 33 * mm, 0, 0, 0, 0)
    d.addPageTemplates(
        [
            PageTemplate(
                "kapak", [Frame(kenar, 20 * mm, genislik, boy - 48 * mm, 0, 0, 0, 0)], kapak
            ),
            PageTemplate("sayfa", [govde], sayfa),
        ]
    )
    sira = iter(range(10**6))

    def baslik(yazi, stil, duzey):
        p = Paragraph(_m(yazi), stil)
        p.duzey, p.sira, p.duz = duzey, next(sira), str(yazi).translate(_ISARET)
        return p

    def tablo(satirlar, basliklar=None, enler=None):
        """Sayı sütunları sağa yaslanır; genişlik en uzun yazıyla orantılıdır, sığmayan yazı kayar."""
        hepsi = ([basliklar] if basliklar else []) + satirlar
        n = max(map(len, hepsi))
        hepsi = [[*r, *[""] * (n - len(r))] for r in hepsi]
        boyut = 7.5 if n <= 7 else 6.5 if n <= 10 else max(4.5, 65 / n)
        sagda = [
            all(
                sayiya(r[k]) or str(r[k]).strip() in ("", "-", "–")
                for r in hepsi[bool(basliklar) :]
            )
            for k in range(n)
        ]
        uzun = [max(4, min(42, max(len(str(r[k])) for r in hepsi))) for k in range(n)]
        if basliklar:  # başlığın en uzun sözcüğü bölünmesin; kalın yazı daha geniştir
            sozcuk = [max((len(x) for x in str(b).split()), default=0) for b in hepsi[0]]
            uzun = [max(u, 1.25 * s + 1) for u, s in zip(uzun, sozcuk, strict=True)]
        kat = min(1, genislik / (sum(uzun) * boyut * 0.62 + 8 * n))
        enler = enler or [(u * boyut * 0.62 + 8) * kat for u in uzun]
        stiller = {
            (kalin, sag): bicim(
                f"h{kalin}{sag}",
                boyut,
                fontName="Hes-Kalin" if kalin else "Hes",
                alignment=2 if sag else 0,
                leading=boyut * 1.25,
            )
            for kalin in (True, False)
            for sag in (True, False)
        }
        hucreler = [
            [
                Paragraph(_m("" if x is None else x), stiller[bool(basliklar) and i == 0, sagda[k]])
                for k, x in enumerate(r)
            ]
            for i, r in enumerate(hepsi)
        ]
        t = Table(hucreler, colWidths=enler, repeatRows=1 if basliklar else 0, hAlign="LEFT")
        stil = [
            ("LINEBELOW", (0, 0), (-1, -1), 0.3, HexColor(CIZGI)),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 4),
            ("RIGHTPADDING", (0, 0), (-1, -1), 4),
            ("TOPPADDING", (0, 0), (-1, -1), 2),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
        ]
        if basliklar:
            stil.append(("BACKGROUND", (0, 0), (-1, 0), HexColor(ACIK)))
        t.setStyle(TableStyle(stil))
        return t

    kapak_baslik = bicim("kapak", 22, fontName="Hes-Kalin", textColor=white, leading=27)
    ogeler = [
        Paragraph(_m(belge["baslik"]), kapak_baslik),
        Paragraph(
            _m(belge.get("alt_baslik", "")), bicim("alt", 11, textColor=white, spaceBefore=4)
        ),
        Spacer(1, 40 * mm),
    ]
    bilgiler = [["Hazırlayan", belge.get("hazirlayan")], ["Tarih", belge.get("tarih")]]
    bilgiler = [r for r in bilgiler + belge.get("kunye", []) if r[1]]
    if bilgiler:
        ogeler.append(tablo(bilgiler, enler=[45 * mm, genislik - 45 * mm]))
    ozet = belge.get("ozet") or []
    if ozet:
        ogeler += [Spacer(1, 8 * mm), Paragraph("Başlıca sonuçlar", h2)]
        ogeler.append(tablo(ozet, enler=[70 * mm, 40 * mm, genislik - 110 * mm]))
    icindekiler = TableOfContents()
    icindekiler.dotsMinLevel = 0
    icindekiler.levelStyles = [
        bicim("i1", 9, fontName="Hes-Kalin", spaceBefore=3, leading=12),
        bicim("i2", 7.5, leftIndent=12, leading=10),
    ]
    ogeler += [
        NextPageTemplate("sayfa"),
        PageBreak(),
        Paragraph("İçindekiler", h1),
        icindekiler,
    ]
    for no, b in enumerate(belge["bolumler"], 1):
        ogeler += [PageBreak(), baslik(f"{no}. {b['ad']}", h1, 0)]
        for p in b["parcalar"]:
            tur = p["tur"]
            if tur == "baslik":
                ogeler.append(baslik(p["metin"], h2, 1))
            elif tur in ("metin", "not", "uyari"):
                ogeler.append(
                    Paragraph(_m(p["metin"]), {"metin": metin, "not": notu}.get(tur, uyari))
                )
            elif tur == "degerler" and p["satirlar"]:
                enler = [genislik * x for x in (0.5, 0.25, 0.25)]
                ogeler += [tablo(p["satirlar"], enler=enler), Spacer(1, 6)]
            elif tur == "tablo" and p["satirlar"]:
                satirlar = p["satirlar"]
                ogeler.append(tablo(satirlar[:EN_COK_PDF_SATIRI], p.get("baslik")))
                if len(satirlar) > EN_COK_PDF_SATIRI:
                    kalan = len(satirlar) - EN_COK_PDF_SATIRI
                    ogeler.append(Paragraph(f"{kalan} satır daha Excel dosyasındadır.", notu))
                ogeler.append(Spacer(1, 6))
            elif tur == "resim":
                w = min(genislik, 150 * mm if p["en"] < 700 else genislik)
                yukseklik = w * p["boy"] / p["en"]
                if yukseklik > 200 * mm:
                    w, yukseklik = w * 200 * mm / yukseklik, 200 * mm
                resim = Image(io.BytesIO(_resim(p)), w, yukseklik, hAlign="LEFT")
                ad = [Paragraph(_m(p["ad"]), h2)] if p.get("ad") and not p.get("adli") else []
                ogeler += [KeepTogether([*ad, resim]), Spacer(1, 6)]
    d.multiBuild(ogeler)
    return cikti.getvalue()


# ---- Excel ----
def xlsx(belge: dict) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    from openpyxl.utils import get_column_letter

    kitap = Workbook()
    kapak = kitap.active
    kapak.title = "Kapak"
    kalin, buyuk = Font(bold=True), Font(bold=True, size=14, color=MAVI[1:])
    dolgu = PatternFill("solid", fgColor=ACIK[1:])
    adlar = {"kapak"}

    def hucre(s, satir, sutun, deger, yazi=None):
        x = sayiya(deger)
        # Metin olarak yazılır: "=" ile başlayan ad Excel'de formül olmasın
        c = s.cell(satir, sutun, x[0] if x else None if deger is None else str(deger))
        if x:
            c.number_format = x[1]
        elif deger is not None:
            c.data_type = "s"
        if yazi:
            c.font = yazi
        return c

    def sayfa_ac(ad):
        temiz = re.sub(r"[\[\]:*?/\\']", " ", str(ad)).strip()[:28] or "Sayfa"
        aday, k = temiz, 2
        while aday.lower() in adlar:
            aday, k = f"{temiz} {k}", k + 1
        adlar.add(aday.lower())
        return kitap.create_sheet(aday)

    def tablo_yaz(s, satir, basliklar, satirlar):
        for k, x in enumerate(basliklar or [], 1):
            hucre(s, satir, k, x, kalin).fill = dolgu
        satir += bool(basliklar)
        for r in satirlar:
            for k, x in enumerate(r, 1):
                hucre(s, satir, k, x)
            satir += 1
        return satir

    hucre(kapak, 1, 1, belge["baslik"], buyuk)
    kunye = [["Tarih", belge.get("tarih")], ["Hazırlayan", belge.get("hazirlayan")]]
    kunye = [r for r in kunye if r[1]] + list(belge.get("kunye", []))
    satir = tablo_yaz(kapak, 3, None, kunye)
    if belge.get("ozet"):
        satir = tablo_yaz(kapak, satir + 1, ["Başlıca sonuçlar", "Değer", "Birim"], belge["ozet"])
    hucre(kapak, satir + 1, 1, "Araştırma ve eğitim içindir.")
    for b in belge["bolumler"]:
        s = sayfa_ac(b["ad"])
        hucre(s, 1, 1, b["ad"], buyuk)
        satir, grafik_no = 3, 0
        for p in b["parcalar"]:
            tur = p["tur"]
            if tur == "baslik":
                hucre(s, satir, 1, p["metin"], kalin)
                satir += 1
            elif tur in ("metin", "not", "uyari"):
                hucre(s, satir, 1, p["metin"])
                satir += 1
            elif tur in ("degerler", "tablo"):
                satir = tablo_yaz(s, satir, p.get("baslik"), p["satirlar"]) + 1
            elif tur == "resim" and p.get("tablo"):
                t, ilk = p["tablo"], satir + 1
                hucre(s, satir, 1, p.get("ad"), kalin)
                satir = tablo_yaz(s, ilk, t["baslik"], t["satirlar"])
                yer = get_column_letter(max(8, len(t["baslik"]) + 2)) + str(ilk)
                s.add_chart(_grafik(s, p, ilk, satir - 1), yer)
                satir = max(satir, ilk + 17) + 1
                grafik_no += 1
        for k in range(1, s.max_column + 1):
            uzun = [
                len(str(c.value))
                for c in s[get_column_letter(k)][:300]
                if c.value is not None and (k > 1 or c.row > 1) and len(str(c.value)) < 60
            ]
            s.column_dimensions[get_column_letter(k)].width = min(45, max([9, *uzun]) + 2)
    kapak.column_dimensions["A"].width = 34
    kapak.column_dimensions["B"].width = 40
    cikti = io.BytesIO()
    kitap.save(cikti)
    return cikti.getvalue()


def _grafik(s, parca: dict, ilk: int, son: int):
    """Tablodan çizilen gerçek Excel grafiği: ilk sütun yatay eksen, öbürleri seri."""
    from openpyxl.chart import BarChart, LineChart, Reference, ScatterChart, Series

    t = parca["tablo"]
    sinif = {"cubuk": BarChart, "egri": ScatterChart}.get(t.get("tip"), LineChart)
    g = sinif()
    g.title, g.height, g.width = parca.get("ad"), 8, 16
    g.y_axis.title, g.x_axis.title = t.get("birim"), t["baslik"][0]
    g.x_axis.delete = g.y_axis.delete = False
    x = Reference(s, min_col=1, min_row=ilk + 1, max_row=son)
    for k in range(2, len(t["baslik"]) + 1):
        y = Reference(s, min_col=k, min_row=ilk, max_row=son)
        if sinif is ScatterChart:
            seri = Series(
                Reference(s, min_col=k, min_row=ilk + 1, max_row=son),
                x,
                title=str(t["baslik"][k - 1]),
            )
            seri.marker.symbol = "none"
            g.series.append(seri)
        else:
            g.add_data(y, titles_from_data=True)
    if sinif is not ScatterChart:
        g.set_categories(x)
    return g
