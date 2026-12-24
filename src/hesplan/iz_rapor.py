"""Raporun "Formüller ve hesap izi" bölümü ve aynı içeriğin CSV'si."""

import csv
import re
from html import escape
from pathlib import Path

from hesplan.formuller import FIYAT, KAYITLAR, SU, deger, iz
from hesplan.kaskat import Kaskat

TURLER = {
    "olcum": "Ölçüm",
    "tahmin": "Tahmin",
    "varsayim": "Varsayım",
    "sentetik": "Sentetik",
    "girdi": "Girdi",
    "hesap": "Hesap",
    "sabit": "Sabit",
}
FORMUL = {k.kimlik: k for k in KAYITLAR}


def izler(kaskat: Kaskat, santraller, ustten=None, ekonomi: dict | None = None) -> list[dict]:
    """Her santralin en çok gelir getiren adımının hesap izi. santraller: simülatör sonuçları."""
    n = kaskat.santraller[0].adim_sayisi
    seriler = [
        {
            "turbin": r.turbin_m3s,
            "savak": r.savak_m3s,
            "hacim": r.hacim_hm3,
            "guc": r.guc_mw,
            "gelir": r.gelir_adim_tl,
            "unite": r.unite,
            "unite_debi": r.unite_debisi_m3s,
            "ustten": ustten[i] if ustten else (0.0,) * n,
        }
        for i, r in enumerate(santraller)
    ]
    toplam = sum(r.gelir_tl for r in santraller)
    return [
        iz(kaskat, seriler, i, max(range(n), key=r.gelir_adim_tl.__getitem__), toplam, ekonomi)
        for i, r in enumerate(santraller)
    ]


def bolum(santral_izleri: list[dict]) -> str:
    parcalar = []
    for z in santral_izleri:
        parcalar.append(
            f"<p>{escape(z['santral'])}, en çok gelir getiren adım: <strong>{z['zaman']}</strong></p>"
        )
        parcalar += [_formul(s) for s in z["satirlar"]]
    return "".join(parcalar)


def _formul(s: dict) -> str:
    k = FORMUL[s["kimlik"]]
    girdiler = "".join(
        f"<tr><td>{_alt(simge)}<td>{escape(ad)}<td>{deger(x)}<td>{birim if x is not None else ''}"
        for (simge, ad, birim, _), x in zip(k.degiskenler, s["degerler"], strict=True)
    )
    simge, ad, birim = k.sonuc
    kontrol = "" if s["yerine"] is None else f"; yerine koyunca {deger(s['yerine'])}"
    if not s["tutuyor"]:
        kontrol += " <strong>(tutmuyor)</strong>"
    notu = f"<p>{escape(s['not'])}</p>" if s["not"] else ""
    return (
        f'<details class="formul"><summary>{escape(k.ad)}: {_alt(simge)} = {deger(s["sonuc"])} {birim}'
        f"</summary><p><code>{_alt(s['denklem'] or k.denklem)}</code></p>"
        f'<div class="tablo"><table><tbody>{girdiler}<tr><td>{_alt(simge)}<td>{escape(ad)}'
        f"<td>{deger(s['sonuc'])}<td>{birim}</tbody></table></div>"
        f'<p class="not">Plandaki değer {deger(s["sonuc"])} {birim}{kontrol}.</p>{notu}'
        f'<p class="not">{k.kimlik}. {escape(k.gecerlilik)} Kaynak: {escape(k.kaynak)}; '
        f"docs/kararlar/{k.belge}. Hesaplayan: {', '.join(k.islevler)}. "
        f"Bağımsız test: {escape('; '.join(k.testler))}.</p></details>"
    )


def _alt(simge: str) -> str:
    """Alt çizgiden sonrası alt simge olur: Q_g."""
    return re.sub(r"_(\w+)", r"<sub>\1</sub>", escape(simge))


def kunye_tablosu(kunye: list[tuple[str, str]]) -> str:
    satirlar = "".join(f"<tr><td>{escape(ad)}<td>{escape(metin)}" for ad, metin in kunye)
    return f'<h2>Hesabın künyesi</h2><table class="kunye"><tbody>{satirlar}</tbody></table>'


def formul_csv(santral_izleri: list[dict], kaynaklar: list, yol: Path) -> None:
    """Türkçe Excel için noktalı virgül ve ondalık virgül. kaynaklar: [tür, ad, açıklama]."""
    etiket = {
        FIYAT: next((t for t, ad, _ in kaynaklar if ad in ("Fiyat", "PTF")), "girdi"),
        SU: next((t for t, ad, _ in kaynaklar if ad.startswith("Gelen su")), "girdi"),
    }
    with yol.open("w", encoding="utf-8-sig", newline="") as dosya:
        yazici = csv.writer(dosya, delimiter=";")
        yazici.writerow(
            ["santral", "zaman", "formul", "denklem", "simge", "ad", "deger", "birim", "tur", "not"]
        )
        for z in santral_izleri:
            for s in z["satirlar"]:
                k = FORMUL[s["kimlik"]]
                denklem = s["denklem"] or k.denklem
                for (simge, ad, birim, tur), x in zip(k.degiskenler, s["degerler"], strict=True):
                    tur = TURLER[etiket.get(tur, tur)]
                    yazici.writerow(
                        [
                            z["santral"],
                            z["zaman"],
                            k.kimlik,
                            denklem,
                            simge,
                            ad,
                            _x(x),
                            birim,
                            tur,
                            "",
                        ]
                    )
                simge, ad, birim = k.sonuc
                yazici.writerow(
                    [
                        z["santral"],
                        z["zaman"],
                        k.kimlik,
                        denklem,
                        simge,
                        ad,
                        _x(s["sonuc"]),
                        birim,
                        "Sonuç",
                        s["not"] or "",
                    ]
                )


def _x(x: float | None) -> str:
    return "" if x is None else f"{x:.10g}".replace(".", ",")
