# 4. Pencereli uygulama

Tarih: 2026-12-22. Durum: geçerli.

## Karar

Ekranlar düz HTML, CSS ve JavaScript ile yazılır. Yalnız bu bilgisayara açık küçük bir Python sunucusu
hesapları yapar. Windows'ta sayfa, tarayıcıda değil uygulamanın kendi penceresinde (pywebview ve
WebView2) açılır. PyInstaller ve Inno Setup, Python istemeyen tek bir kurulum dosyası üretir.

## Neden

| Seçenek | Neden seçilmedi |
| --- | --- |
| Streamlit | Her tıklamada sayfa baştan çalışır; Excel'den tabloya yapıştırma ve eşzamanlı grafikler sınırlı, paketlemesi zor |
| Qt (PySide6) | Grafik ve tablo hazır gelir, ama paket çok büyür ve rapordaki çizimler yeniden yazılır |
| Electron, Tauri | İkinci bir derleme düzeni ister, hesap yine Python'da kalır |

## Kurallar

- Hesap modülleri `hesplan.uygulama` paketini içe aktarmaz.
- Uygulama internet istemez; sayfa dışarıdan dosya yüklemez.
- Sunucu yalnız `127.0.0.1` adresini dinler ve her açılışta değişen bir anahtar ister.
- Projeler kullanıcı klasöründeki `HES Planlayici` klasörüne yazılır. Son hâl ayrıca otomatik saklanır.
- Yüzde ve milyon TL gibi ekran birimleri yalnız ekranda kullanılır; dosyada çekirdeğin birimleri durur.
- Çalışma, girdilerinin kopyasıyla birlikte saklanır. Model değişince eski sonucun güncel olmadığı yazılır.

## Bilinen eksikler

- Kurulum dosyası imzalı değildir. Windows ilk açılışta uyarır; Akıllı Uygulama Denetimi açık
  bilgisayarlarda tamamen engelleyebilir. O durumda `uv run hesplan ac` kullanılır.
- macOS ve Linux'ta uygulama tarayıcıda açılır.
