"""Türkiye'deki barajların ve HES'lerin yerlerini Overture Maps'ten alıp uygulamaya koyar.

Yalnız kurulum dosyası hazırlanırken çalışır; liste depoda durmaz (.gitignore). Kaynak kayıtlar
OpenStreetMap'tendir, lisansı ODbL'dir. İşletmeci adı alınmaz.

    uv run --no-project --with pyarrow --with shapely python paket/baraj_listesi.py
"""

import json
import math
import os
import re
import sys
import urllib.request
from pathlib import Path
from urllib.parse import urlparse

HEDEF = Path(__file__).parents[1] / "src/hesplan/uygulama/web/barajlar.json"
KOVA = "overturemaps-us-west-2"
KUTU = (25.6, 35.8, 44.9, 42.2)  # batı, güney, doğu, kuzey; derece
EN_AZ_KAYIT = 1000  # bundan azı gelirse kaynak değişmiş demektir


def _surum() -> str:
    adres = f"https://{KOVA}.s3.us-west-2.amazonaws.com/?prefix=release/&delimiter=/"
    with urllib.request.urlopen(adres, timeout=60) as yanit:
        return max(re.findall(r"release/(\d{4}-\d\d-\d\d\.\d+)/", yanit.read().decode()))


def _km(a, b) -> float:
    dx = (a[2] - b[2]) * math.cos(math.radians((a[1] + b[1]) / 2))
    return 111.2 * math.hypot(a[1] - b[1], dx)


def _mw(metin: str | None) -> float | None:
    m = re.fullmatch(r"\s*([\d.,]+)\s*([kMG])W[pe]?\s*", metin or "")
    if not m:
        return None
    sayi = float(m[1].replace(",", "."))
    return round(sayi * {"k": 0.001, "M": 1, "G": 1000}[m[2]], 3)


def sadelestir(kayitlar: list[list]) -> list[list]:
    """Aynı barajın parçalarını birleştirir.

    Kayıt: [ad veya None, enlem, boylam, tür, MW, yükseklik m]. Aynı türde ve adda, 5 km'den yakın
    kayıtlar tek olur. Adsız kayıt, aynı türde başka bir kayda 1 km'den yakınsa atılır.
    """
    sonuc: list[list] = []
    hucreler: dict[tuple, list] = {}
    for k in sorted(kayitlar, key=lambda x: (x[0] is None, x[0] or "", x[1], x[2])):
        y, x = int(k[1] * 10), int(k[2] * 10)
        yakin = [
            d
            for a in (-1, 0, 1)
            for b in (-1, 0, 1)
            for d in hucreler.get((k[3], y + a, x + b), [])
            if _km(d, k) < (1 if k[0] is None else 5) and (k[0] is None or d[0] == k[0])
        ]
        if yakin:
            if k[0] is not None:
                for n in (4, 5):
                    yakin[0][n] = max((v for v in (yakin[0][n], k[n]) if v), default=None)
            continue
        sonuc.append(list(k))
        hucreler.setdefault((k[3], y, x), []).append(sonuc[-1])
    return sonuc


def main() -> int:
    import pyarrow.compute as pc
    import pyarrow.dataset as ds
    import shapely
    from pyarrow import fs

    ek = {}
    if vekil := os.environ.get("HTTPS_PROXY"):
        v = urlparse(vekil)
        ek["proxy_options"] = {"scheme": v.scheme, "host": v.hostname, "port": v.port}
    s3 = fs.S3FileSystem(anonymous=True, region="us-west-2", **ek)
    surum = _surum()

    def tablo(yol: str, sutunlar: list[str], suzgec) -> list[dict]:
        veri = ds.dataset(f"{KOVA}/release/{surum}/{yol}/", filesystem=s3, format="parquet")
        return veri.to_table(columns=sutunlar, filter=suzgec).to_pylist()

    ulke = tablo(
        "theme=divisions/type=division_area",
        ["geometry"],
        (pc.field("country") == "TR") & (pc.field("subtype") == "country"),
    )
    sinir = shapely.union_all([shapely.from_wkb(x["geometry"]) for x in ulke])
    shapely.prepare(sinir)
    bati, guney, dogu, kuzey = KUTU
    x0, y0 = pc.field("bbox", "xmin"), pc.field("bbox", "ymin")
    satirlar = tablo(
        "theme=base/type=infrastructure",
        ["names", "class", "source_tags", "height", "geometry"],
        (x0 > bati)
        & (x0 < dogu)
        & (y0 > guney)
        & (y0 < kuzey)
        & pc.field("class").isin(["dam", "plant"]),
    )
    kayitlar = []
    for r in satirlar:
        etiket = dict(r["source_tags"] or [])
        hes = r["class"] == "plant"
        if hes and "hydro" not in etiket.get("plant:source", ""):
            continue
        yer = shapely.from_wkb(r["geometry"]).centroid
        if not shapely.contains_xy(sinir, yer.x, yer.y):
            continue
        adlar = r["names"] or {}
        ad = dict(adlar.get("common") or []).get("tr") or adlar.get("primary")
        guc = _mw(etiket.get("plant:output:electricity")) if hes else None
        yuk = r["height"] if not hes and 1 < (r["height"] or 0) < 300 else None
        tur = "hes" if hes else "baraj"
        kayitlar.append([ad, round(yer.y, 5), round(yer.x, 5), tur, guc, yuk])
    liste = sadelestir(kayitlar)
    if len(liste) < EN_AZ_KAYIT:
        print(f"Yalnız {len(liste)} kayıt geldi, liste yazılmadı", file=sys.stderr)
        return 1
    veri = {"barajlar": liste, "tarih": surum[:10]}
    metin = json.dumps(veri, ensure_ascii=False, separators=(",", ":"))
    HEDEF.write_text(metin, encoding="utf-8")
    adli = sum(k[0] is not None for k in liste)
    print(f"{len(liste)} kayıt ({adli} adlı), {HEDEF.stat().st_size // 1024} KB, sürüm {surum}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
