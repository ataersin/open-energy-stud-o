# 0026: SCADA'dan ölçüm okuma

- Uygulama yalnız okur. Modbus'ın 03 (holding) ve 04 (input) işlevleri dışında istek oluşturulamaz; üniteye, kapağa
  veya cihaza komut gönderilmez.
- İki kaynak vardır: Modbus TCP ve SCADA'nın yazdığı CSV dosyası. CSV'de son tamamlanmış satır alınır; yazımı süren
  satır atlanır.
- Dört ölçüm: göl kotu, gelen akış, santral gücü, çalışan ünite. Göl kotu, projedeki kot-hacim eğrisiyle hacme çevrilir.
- Ölçümler gün içi plana ancak kullanıcı düğmeye basınca yazılır. Ünite sayısı değişmişse son açma kapamadan beri geçen
  süre sıfırlanır.
- Uygulama ekranı açıkken okur; ölçümler dosyaya kaydedilmez. OPC UA, IEC 60870-5-104 ve kullanıcı yetkisi yoktur.
- Modbus şifresizdir. Santral ağına erişim, işletmenin otomasyon sorumlusunun iznini gerektirir.
- İstek ve yanıt biçimi [Modbus belgesindeki](https://cars.uchicago.edu/software/epics/Modbus_Application_Protocol_V1_1b.pdf)
  örnekle sınandı. Gerçek bir santral cihazıyla denenmedi.
