"""Türkiye'nin 25 havzasında DSİ'nin yayımladığı ortalama akış ve bir yerin bundan bulunan akış derinliği.

Kurallar ve kaynaklar: docs/kararlar/0042-gelen-debi.md
"""

import math

# Ad, yağış alanı (km2), yıllık ortalama akış (km3, DSİ 2022), NASA yağışıyla Turc akışının havza ortalaması
# (mm/yıl) ve havzanın içindeki örnek noktalar (enlem, boylam). Noktalar elle seçildi, havza sınırı değildir
HAVZALAR = (
    (
        "Meriç-Ergene",
        14486,
        1.6,
        110,
        "41.9,26.8 41.6,27.2 41.3,26.7 41.2,27.4 41.5,27.7 41.7,27.3",
    ),
    (
        "Marmara",
        23074,
        7.4,
        127,
        "41.6,27.9 41.1,28.6 41.0,29.7 40.7,29.9 40.5,29.2 40.2,26.6 40.2,27.2 40.8,27.2",
    ),
    (
        "Susurluk",
        24319,
        4.5,
        127,
        "40.1,28.9 39.8,28.2 39.4,28.2 39.6,28.9 39.4,29.4 39.8,29.5 39.2,28.9",
    ),
    ("Kuzey Ege", 9861, 1.8, 92, "39.8,26.4 39.9,26.9 39.6,26.9 39.2,27.2 39.0,27.1 39.2,27.6"),
    (
        "Gediz",
        17137,
        1.5,
        98,
        "38.6,27.4 38.5,27.9 38.4,28.5 38.7,28.8 39.0,28.4 38.9,29.3 38.9,27.8",
    ),
    ("Küçük Menderes", 6963, 0.5, 103, "38.2,27.4 38.1,27.9 38.25,28.2 38.3,27.0"),
    (
        "Büyük Menderes",
        25960,
        2.7,
        124,
        "37.8,27.7 37.8,28.4 37.5,28.0 37.9,29.0 37.6,28.7 38.3,29.6 38.2,30.1 37.8,29.4",
    ),
    (
        "Batı Akdeniz",
        20956,
        6.2,
        245,
        "37.0,28.3 37.0,28.8 36.8,29.1 36.6,29.4 37.1,29.5 36.5,29.9 36.7,29.9 37.2,28.6",
    ),
    (
        "Antalya",
        20249,
        12.8,
        176,
        "37.0,30.4 37.2,30.9 37.6,30.8 37.9,30.9 36.9,31.6 37.2,31.3 36.6,32.0 37.5,31.2 37.1,30.7",
    ),
    ("Burdur Göller", 6294, 0.2, 147, "37.7,30.2 37.5,29.9 37.6,29.7 37.8,30.0"),
    ("Akarçay", 7995, 0.4, 72, "38.7,30.6 38.5,31.0 38.6,31.3 38.9,30.6"),
    (
        "Sakarya",
        63303,
        6.0,
        84,
        "40.7,30.5 40.3,30.3 39.8,30.4 39.4,30.0 39.4,31.0 39.0,31.5 39.4,32.0 39.9,32.5 40.2,31.8 40.5,31.2 39.0,32.2 40.1,29.9 39.2,30.5",
    ),
    (
        "Batı Karadeniz",
        28855,
        10.3,
        228,
        "41.0,31.2 41.3,31.8 41.2,32.4 40.8,31.7 41.6,32.6 41.8,33.2 41.8,34.0 41.7,34.8 40.9,32.4 41.4,33.0",
    ),
    (
        "Yeşilırmak",
        39595,
        6.9,
        156,
        "40.4,36.5 40.7,35.8 40.0,36.2 40.3,37.5 40.1,38.3 40.6,37.2 39.9,35.3 40.5,35.0 40.9,35.6 40.2,38.9 41.1,36.6",
    ),
    (
        "Kızılırmak",
        82181,
        6.5,
        94,
        "39.8,37.8 39.6,37.0 39.2,36.2 38.7,35.5 38.6,34.6 39.0,34.2 39.4,33.6 40.0,33.6 40.6,33.5 41.0,34.0 41.3,34.3 40.2,34.4 39.8,34.5 41.3,35.5 39.9,38.4",
    ),
    (
        "Konya Kapalı",
        49930,
        2.2,
        81,
        "37.8,32.5 37.6,33.2 38.2,32.8 38.6,33.4 37.6,34.2 38.2,34.2 38.4,32.4 37.5,31.9 37.2,32.6 37.3,33.6",
    ),
    (
        "Doğu Akdeniz",
        21150,
        7.0,
        193,
        "36.4,32.4 36.8,32.5 36.6,33.0 37.0,32.4 36.4,33.4 36.9,33.4 36.9,34.1 37.1,34.5 36.7,33.8",
    ),
    (
        "Seyhan",
        22035,
        6.2,
        63,
        "37.4,35.3 37.9,35.4 38.3,35.9 38.6,36.3 37.8,35.9 38.8,36.6 37.0,35.3 37.6,34.9 38.2,36.2",
    ),
    ("Asi", 7886, 1.6, 64, "36.2,36.2 36.6,36.4 36.9,36.6 36.3,36.4 36.6,36.7"),
    (
        "Ceyhan",
        21391,
        7.4,
        64,
        "37.1,35.8 37.4,36.3 37.6,36.8 38.1,36.8 38.2,37.2 37.9,37.2 37.5,37.2 38.4,37.0 37.8,36.4",
    ),
    (
        "Fırat-Dicle",
        176143,
        54.5,
        101,
        "39.8,39.6 39.9,40.6 39.5,42.0 39.2,43.0 39.0,41.4 38.8,40.5 39.3,39.4 39.3,38.4 38.7,38.4 38.3,37.7 38.7,39.4 37.8,38.4 37.4,37.8 37.2,38.8 37.0,39.8 38.1,39.6 38.3,40.2 38.4,41.0 38.1,41.6 38.1,42.3 37.7,42.4 37.5,43.4 37.4,44.2 37.8,40.8 37.4,41.2 38.0,43.0 39.6,41.1",
    ),
    (
        "Doğu Karadeniz",
        22846,
        16.4,
        442,
        "40.95,40.5 40.9,40.0 40.8,39.5 40.8,38.9 40.75,38.4 40.8,37.8 41.2,41.2 41.3,41.4 40.6,38.4 41.05,40.8 40.95,37.4",
    ),
    (
        "Çoruh",
        20248,
        7.1,
        553,
        "40.3,40.2 40.4,40.8 40.6,41.2 40.8,41.7 41.1,41.8 40.6,41.9 41.3,42.2 40.5,41.6 41.0,42.1",
    ),
    (
        "Aras",
        27775,
        4.6,
        201,
        "40.0,41.8 39.9,42.6 40.1,43.4 40.6,43.0 41.0,42.9 39.8,43.9 39.7,42.2 40.7,42.6 39.9,41.8 40.3,42.6",
    ),
    (
        "Van Gölü",
        17861,
        2.5,
        94,
        "38.6,43.0 38.4,43.5 38.7,43.8 39.0,43.4 38.4,42.6 38.9,42.8 38.9,44.0 38.2,43.2",
    ),
)
NOKTALAR = [
    (float(e), float(b), ad, 1e6 * akis / alan, float(turc))
    for ad, alan, akis, turc, noktalar in HAVZALAR
    for e, b in (n.split(",") for n in noktalar.split())
]
KOMSU = 4  # ağırlıklı ortalamaya giren en yakın nokta sayısı
EN_UZAK_KM = 120  # en yakın nokta bundan uzaksa yer Türkiye'nin dışında sayılır
YEREL_US = 0.25  # yerin yağıştan bulunan akışının havzasınınkine oranı bu üsle girer
YEREL_SINIR = (0.5, 2.0)
ARALIK = (0.6, 1.6)  # ölçülen akışın hesaba oranı; 18 istasyonun yaklaşık onda sekizi


def _uzaklik_km(e1: float, b1: float, e2: float, b2: float) -> float:
    return 111.2 * math.hypot(e1 - e2, (b1 - b2) * math.cos(math.radians((e1 + e2) / 2)))


def akis_derinligi(enlem: float, boylam: float, turc_mm: float) -> dict | None:
    """Yerin yıllık akışı, mm: havzanın DSİ ortalaması x (yerin Turc akışı / havzanınki)^0,25.

    Havza sınırında sıçrama olmasın diye en yakın dört noktanın değerleri uzaklığın karesiyle
    ağırlıklanır. Türkiye dışında None."""
    yakin = sorted((_uzaklik_km(enlem, boylam, e, b), ad, q, t) for e, b, ad, q, t in NOKTALAR)
    if yakin[0][0] > EN_UZAK_KM:
        return None
    yakin = yakin[:KOMSU]
    agirlik = [1 / max(d, 1.0) ** 2 for d, *_ in yakin]

    def ortala(degerler):
        return sum(a * x for a, x in zip(agirlik, degerler, strict=True)) / sum(agirlik)

    verim = ortala([q for *_, q, _ in yakin])
    turc = ortala([t for *_, t in yakin])
    kat = min(YEREL_SINIR[1], max(YEREL_SINIR[0], (max(0.0, turc_mm) / turc) ** YEREL_US))
    return {"akis_mm": verim * kat, "havza": yakin[0][1], "havza_mm": verim, "yerel_kat": kat}
