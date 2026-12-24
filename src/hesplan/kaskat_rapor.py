"""Kaskat planını run.json, santral başına plan CSV'si ve tek dosyalık HTML rapor olarak yazar."""

import json
import math
from dataclasses import replace
from html import escape
from pathlib import Path

from hesplan.iz_rapor import bolum, izler
from hesplan.kaskat import Kaskat, KaskatSonucu, duz_isletme_kaskat
from hesplan.planlayici import CozumYok, planla_ayri_ayri, planla_kaskat
from hesplan.rapor import (
    doldur,
    ortak_kayit,
    plan_csv,
    sayi,
    senaryo_dosyalari,
    svg,
    varsayim,
)


def kaskat_yaz(kaskat: Kaskat, yol: Path, klasor: Path) -> tuple[KaskatSonucu, Path]:
    """Planlar, dosyaları yazar; planı ve HTML raporun yolunu verir."""
    plan, duz = planla_kaskat(kaskat), duz_isletme_kaskat(kaskat)
    try:
        ayri = planla_ayri_ayri(kaskat)
    except CozumYok:  # üst santralin kendi planı alttakini sınırlarının dışına itebilir
        ayri = None
    klasor.mkdir(parents=True, exist_ok=True)
    kayit = _kayit(kaskat, plan, ayri, duz, yol)
    (klasor / "run.json").write_text(
        json.dumps(kayit, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    for i, (santral, sonuc) in enumerate(zip(kaskat.santraller, plan.santraller, strict=True)):
        toplam = zip(santral.giris_m3s, plan.ustten_gelen_m3s[i], strict=True)
        gelenli = replace(santral, giris_m3s=tuple(a + b for a, b in toplam))
        plan_csv(gelenli, sonuc, klasor / f"plan_{i + 1}.csv")
    rapor = klasor / "rapor.html"
    rapor.write_text(kaskat_html(kaskat, plan, ayri, duz), encoding="utf-8")
    return plan, rapor


def _kayit(kaskat, plan, ayri, duz, yol: Path) -> dict:
    dosyalar = [yol]
    for s in json.loads(yol.read_text("utf-8-sig"))["santraller"]:
        dosyalar += senaryo_dosyalari(yol.parent / s["senaryo_dosyasi"])
    return {
        **ortak_kayit(kaskat.ad, dosyalar),
        "sonuc": {
            "gelir_tl": plan.gelir_tl,
            "enerji_mwh": plan.enerji_mwh,
            "yolda_ilk_hm3": plan.yolda_ilk_hm3,
            "yolda_son_hm3": plan.yolda_son_hm3,
            "hacim_artigi_m3": plan.hacim_artigi_m3,
            "santraller": [
                {
                    "ad": s.ad,
                    "gelir_tl": r.gelir_tl,
                    "enerji_mwh": r.enerji_mwh,
                    "savak_hm3": r.savak_hm3,
                    "son_hacim_hm3": r.son_hacim_hm3,
                    "start_sayisi": r.start_sayisi,
                    "start_gideri_tl": r.start_gideri_tl,
                }
                for s, r in zip(kaskat.santraller, plan.santraller, strict=True)
            ],
        },
        "ayri_ayri_gelir_tl": ayri.gelir_tl if ayri else None,
        "duz_isletme": {"gelir_tl": duz.gelir_tl, "sinirlara_uyuyor": not duz.ihlal_var},
    }


def kaskat_html(
    kaskat: Kaskat, plan: KaskatSonucu, ayri, duz, santral_izleri=None, kunye: str = ""
) -> str:
    ilk = kaskat.santraller[0]
    saatler = [z.strftime("%d.%m %H:%M") for z in ilk.zamanlar]
    grafikler = [("Fiyat", "TL/MWh", ilk.fiyat_tl_mwh, 0, [], 0)]
    for s, r in zip(kaskat.santraller, plan.santraller, strict=True):
        sinir = [("en az", s.rezervuar.min_hm3), ("en çok", s.rezervuar.maks_hm3)]
        grafikler += [
            (f"{s.ad}: türbin debisi", "m³/s", r.turbin_m3s, 1, [], 0),
            (f"{s.ad}: hacim", "hm³", r.hacim_hm3, 3, sinir, s.rezervuar.baslangic_hm3),
        ]
    veri = {
        "saat": saatler,
        "adlar": [ad for ad, *_ in grafikler],
        "seri": [[f"{sayi(x, b)} {birim}" for x in s] for _, birim, s, b, *_ in grafikler],
    }
    savak = math.fsum(r.savak_hm3 for r in plan.santraller)
    kutular = [
        ("Toplam gelir", sayi(plan.gelir_tl), "TL"),
        ("Toplam enerji", sayi(plan.enerji_mwh, 1), "MWh"),
        ("Savaklanan su", sayi(savak, 3), "hm³"),
        ("Sonda yoldaki su", sayi(math.fsum(plan.yolda_son_hm3), 3), "hm³"),
    ]
    parcalar = {
        "BASLIK": escape(kaskat.ad),
        "OZET": _ozet(plan, ayri, duz),
        "KUTULAR": "".join(
            f"<div><span>{ad}</span><strong>{deger}</strong> {birim}</div>"
            for ad, deger, birim in kutular
        ),
        "VARSAYIM": varsayim(kaskat.santraller, plan.santraller),
        "FORMULLER": bolum(santral_izleri or izler(kaskat, plan.santraller, plan.ustten_gelen_m3s)),
        "KUNYE": kunye,
        "KARSILASTIRMA": _karsilastirma(kaskat, plan, ayri, duz),
        "GRAFIKLER": "".join(
            f"<figure><figcaption>{escape(ad)} <span>{birim}</span></figcaption>"
            f"{svg(seri, basamakli=not cizgi, cizgiler=cizgi, saatler=saatler, ilk=bas)}</figure>"
            for ad, birim, seri, _, cizgi, bas in grafikler
        ),
        "SU": _su_tablosu(kaskat, plan),
        "VERI": json.dumps(veri, ensure_ascii=False).replace("<", "\\u003c"),
    }
    return doldur("kaskat.html", parcalar)


def _ozet(plan, ayri, duz) -> str:
    if ayri is None:
        return (
            "Santraller ayrı ayrı planlansaydı alttaki santral kendi sınırlarına uyamazdı. "
            "Ortak plan bütün sınırlara uyuyor."
        )
    fark = plan.gelir_tl - ayri.gelir_tl
    if fark < 1:
        return (
            "Bu örnekte santralleri birlikte planlamak, ayrı ayrı planlamaya göre gelir eklemiyor."
        )
    return (
        f"Santralleri birlikte planlamak, her birini ayrı planlamaya göre {sayi(fark)} TL "
        f"{_oran(fark, ayri.gelir_tl)}fazla gelir getiriyor."
    )


def _oran(fark: float, taban: float) -> str:
    return f"(%{sayi(100 * fark / taban, 1)}) " if taban > 0 else ""


def _karsilastirma(kaskat, plan, ayri, duz) -> str:
    adlar = "".join(f"<th>{escape(s.ad)} TL" for s in kaskat.santraller)
    satirlar = []
    for ad, sonuc in (
        ("Birlikte planlama", plan),
        ("Ayrı ayrı planlama", ayri),
        ("Düz işletme", duz),
    ):
        if sonuc is None:
            satirlar.append(
                f'<tr><td>{ad}<td colspan="{len(kaskat.santraller) + 1}">sınırlara uymuyor'
            )
            continue
        not_ = " (sınırlara uymuyor)" if sonuc.ihlal_var else ""
        gelirler = "".join(f"<td>{sayi(r.gelir_tl)}" for r in sonuc.santraller)
        satirlar.append(f"<tr><td>{ad}{not_}{gelirler}<td>{sayi(sonuc.gelir_tl)}")
    return (
        f"<table><thead><tr><th>Yöntem{adlar}<th>Toplam TL</thead>"
        f"<tbody>{''.join(satirlar)}</tbody></table>"
    )


def _su_tablosu(kaskat: Kaskat, plan: KaskatSonucu) -> str:
    carpan = kaskat.santraller[0].hm3_carpani
    satirlar = []
    for i, (s, r) in enumerate(zip(kaskat.santraller, plan.santraller, strict=True)):
        baypas = math.fsum(s.can_suyu_m3s) if s.santral.can_suyu_yolu == "baypas" else 0.0
        degerler = (
            s.rezervuar.baslangic_hm3,
            math.fsum(s.giris_m3s) * carpan,
            math.fsum(plan.ustten_gelen_m3s[i]) * carpan,
            -math.fsum(r.turbin_m3s) * carpan,
            -r.savak_hm3,
            -baypas * carpan,
            r.son_hacim_hm3,
        )
        hucreler = "".join(f"<td>{sayi(x, 3)}" for x in degerler)
        satirlar.append(f"<tr><td>{escape(s.ad)}{hucreler}")
    yolda = "".join(
        f"<p>{escape(ust.ad)} ile {escape(alt.ad)} arasında yoldaki su: başta {sayi(a, 3)}, "
        f"sonda {sayi(b, 3)} hm³. Ulaşım süresi {sayi(bag.ulasim_saat, 2)} saat.</p>"
        for ust, alt, bag, a, b in zip(
            kaskat.santraller,
            kaskat.santraller[1:],
            kaskat.baglantilar,
            plan.yolda_ilk_hm3,
            plan.yolda_son_hm3,
        )
    )
    return (
        "<table><thead><tr><th>hm³<th>Başta<th>Ara havza<th>Üstten gelen<th>Türbin<th>Savak"
        f"<th>Baypas can suyu<th>Sonda</thead><tbody>{''.join(satirlar)}</tbody></table>{yolda}"
    )
