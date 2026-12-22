"""Ekonomik analizi ekonomi.json ve tek dosyalık HTML rapor olarak yazar."""

import json
from dataclasses import asdict
from html import escape
from itertools import accumulate
from pathlib import Path

from hesplan.ekonomi import EkonomiSonucu, degerlendir, duyarlilik
from hesplan.proje import ProjeGirdisi
from hesplan.rapor import doldur, sayi

MN = 1e6


def ekonomi_yaz(girdi: ProjeGirdisi, klasor: Path) -> tuple[EkonomiSonucu, Path]:
    klasor.mkdir(parents=True, exist_ok=True)
    ana = degerlendir(girdi.ana)
    duz = degerlendir(girdi.duz) if girdi.duz else None
    kayit = {
        "girdi": asdict(girdi.ana),
        "notlar": girdi.notlar,
        "sonuc": asdict(ana),
        "duz_isletme": asdict(duz) if duz else None,
    }
    (klasor / "ekonomi.json").write_text(
        json.dumps(kayit, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    rapor = klasor / "ekonomi.html"
    rapor.write_text(ekonomi_html(girdi, ana, duz), encoding="utf-8")
    return ana, rapor


def yuzde(x: float | None) -> str:
    return "yok" if x is None else "%" + sayi(100 * x, 1)


def _yil(x: float | None) -> str:
    return "ödemiyor" if x is None else sayi(x, 1) + " yıl"


def ekonomi_html(girdi: ProjeGirdisi, ana: EkonomiSonucu, duz: EkonomiSonucu | None) -> str:
    p = girdi.ana
    r = "%" + sayi(100 * p.iskonto_orani, 1)
    yon = "değer yaratıyor" if ana.npv_tl > 0 else "değer yaratmıyor"
    ozet = f"Proje {r} reel iskonto oranında {yon}: NPV {sayi(ana.npv_tl / MN, 1)} milyon TL."
    if duz:
        if (duz.npv_tl > 0) == (ana.npv_tl > 0):
            ozet += " Fiyata bakmayan düz işletmede de sonuç aynı yönde."
        else:
            ozet += (
                f" Düz işletmede ise NPV {sayi(duz.npv_tl / MN, 1)} milyon TL; "
                "yani sonuç, suyun doğru saate saklanmasına bağlı."
            )
    sutunlar = [("Saatlik plan" if girdi.duz or girdi.notlar else "Proje", p, ana)]
    if duz:
        sutunlar.append(("Düz işletme", girdi.duz, duz))
    olculer = [
        ("Yıllık üretim (GWh)", lambda q, s: sayi(q.yillik_enerji_mwh / 1000, 1)),
        ("Ortalama satış fiyatı (TL/MWh)", lambda q, s: sayi(q.ortalama_fiyat_tl_mwh)),
        (
            "Yıllık gelir (milyon TL)",
            lambda q, s: sayi(q.yillik_enerji_mwh * q.ortalama_fiyat_tl_mwh / MN, 1),
        ),
        ("NPV (milyon TL)", lambda q, s: sayi(s.npv_tl / MN, 1)),
        ("IRR", lambda q, s: yuzde(s.irr)),
        ("LCOE (TL/MWh)", lambda q, s: "yok" if s.lcoe_tl_mwh is None else sayi(s.lcoe_tl_mwh)),
        ("Geri ödeme", lambda q, s: _yil(s.geri_odeme_yil)),
        ("İskontolu geri ödeme", lambda q, s: _yil(s.iskontolu_geri_odeme_yil)),
    ]
    notlar = [*girdi.notlar, *(f"{ad}: {s.irr_notu}" for ad, _, s in sutunlar if s.irr_notu)]
    seriler = [list(accumulate(y.net_tl / MN for y in s.yillar)) for _, _, s in sutunlar]
    aciklama = "".join(
        f'<span><i class="{("", "iki")[i]}"></i>{ad}</span>'
        for i, (ad, _, _) in enumerate(sutunlar)
    )
    return doldur(
        "ekonomi.html",
        {
            "BASLIK": escape(p.ad),
            "OZET": ozet,
            "NOTLAR": "".join(f'<p class="uyari not">{escape(n)}</p>' for n in notlar),
            "GOSTERGELER": "<thead><tr><th>Gösterge"
            + "".join(f"<th>{ad}" for ad, _, _ in sutunlar)
            + "</thead><tbody>"
            + "".join(
                f"<tr><td>{ad}" + "".join(f"<td>{f(q, s)}" for _, q, s in sutunlar)
                for ad, f in olculer
            )
            + "</tbody>",
            "ACIKLAMA": aciklama if duz else "",
            "BIRIKIM": _birikim_svg(seriler),
            "DUYARLILIK": _tornado_svg(duyarlilik(p), ana.npv_tl),
            "YILLAR": "".join(
                "<tr>"
                + f"<td>{y.yil}"
                + "".join(
                    f"<td>{sayi(x / MN, 1)}"
                    for x in (
                        y.yatirim_tl,
                        y.gelir_tl,
                        y.isletme_tl + y.yenileme_tl,
                        y.vergi_tl,
                        y.hurda_tl,
                        y.net_tl,
                        birikim * MN,
                    )
                )
                for y, birikim in zip(ana.yillar, seriler[0], strict=True)
            ),
        },
    )


EN, BOY, SOL, UST, ALT = 760, 240, 70, 12, 26


def _birikim_svg(seriler: list[list[float]]) -> str:
    n = len(seriler[0])
    alt, ust = min(0, *map(min, seriler)), max(0, *map(max, seriler))
    if ust - alt < 1e-9:
        ust = alt + 1
    x = lambda i: SOL + i * (EN - SOL - 14) / max(1, n - 1)
    y = lambda v: UST + (ust - v) / (ust - alt) * (BOY - UST - ALT)
    parca = [f'<svg viewBox="0 0 {EN} {BOY}" role="img">']
    for v in {alt, 0.0, ust}:
        sinif = "eksen" if v == 0 else "izgara"
        parca.append(
            f'<line class="{sinif}" x1="{SOL}" x2="{EN - 14}" y1="{y(v):.1f}" y2="{y(v):.1f}"/>'
        )
        if v == 0 or abs(y(v) - y(0)) > 14:
            parca.append(
                f'<text x="{SOL - 6}" y="{y(v) + 4:.1f}" text-anchor="end">{sayi(v)}</text>'
            )
    for i in range(0, n, max(1, -(-n // 10))):
        parca.append(f'<text x="{x(i):.1f}" y="{BOY - 6}" text-anchor="middle">{i}</text>')
    for k in reversed(range(len(seriler))):
        nokta = " ".join(f"{x(i):.1f},{y(v):.1f}" for i, v in enumerate(seriler[k]))
        parca.append(f'<polyline class="{"seri2" if k else ""}" points="{nokta}"/>')
    genis = (EN - SOL - 14) / max(1, n - 1)
    for i in range(n):  # her yıl için geniş, görünmez ipucu alanı
        metin = f"{i}. yıl: " + " / ".join(sayi(s[i], 1) for s in seriler) + " milyon TL"
        parca.append(
            f'<rect x="{x(i) - genis / 2:.1f}" y="0" width="{genis:.1f}" height="{BOY}" '
            f'fill="transparent"><title>{metin}</title></rect>'
        )
    return "".join([*parca, "</svg>"])


def _tornado_svg(satirlar: list[tuple[str, float, float]], temel: float) -> str:
    degerler = [temel, *(v for _, a, b in satirlar for v in (a, b))]
    alt, ust = min(degerler), max(degerler)
    if ust - alt < 1e-9:
        ust = alt + 1
    sol, sag, kalin, ara = 190, 70, 18, 38
    x = lambda v: sol + (v - alt) / (ust - alt) * (EN - sol - sag)
    boy = 22 + ara * len(satirlar)
    parca = [f'<svg viewBox="0 0 {EN} {boy}" role="img">']
    for i, (ad, dusuk, yuksek) in enumerate(satirlar):
        ust_y = 24 + i * ara
        parca.append(f'<text x="0" y="{ust_y + 13}">{ad}</text>')
        for v, sinif in ((dusuk, "dolgu2"), (yuksek, "dolgu")):
            bas, son = sorted((x(temel), x(v)))
            sola = v < temel
            parca.append(
                f'<rect class="{sinif}" x="{bas:.1f}" y="{ust_y}" width="{son - bas:.1f}" '
                f'height="{kalin}"/><text x="{x(v) + (-5 if sola else 5):.1f}" y="{ust_y + 13}" '
                f'text-anchor="{"end" if sola else "start"}">{sayi(v / MN)}</text>'
            )
    parca.append(
        f'<line class="eksen" x1="{x(temel):.1f}" x2="{x(temel):.1f}" y1="16" y2="{boy}"/>'
        f'<text x="{x(temel):.1f}" y="11" text-anchor="middle">temel {sayi(temel / MN)}</text></svg>'
    )
    return "".join(parca)
