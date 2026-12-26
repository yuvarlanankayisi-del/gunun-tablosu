# Günün Tablosu: kaldığımız yer (26.12.2026)

Yeni sohbette şunu yaz: "gunun-tablosu deposundaki DEVAM.md dosyasını oku ve kaldığın yerden devam et."

## Amaç
Günün Kelimesi uygulamasında sağa sola kaydırılan iki kart: Kelime ve Tablo.
Tablo detaylara sırayla yakınlaşarak kısa Türkçe metinle anlatılır, sonda tam tablo.

## Yapılanlar
- İçerik üretici (bu depo): tools/uret.py, Actions > "Tablo uret".
- Ücretsiz Gemini planında Pro kotası 0. Depo değişkeni GEMINI_MODEL = gemini-3.5-flash-lite (günde 500 istek).
- Üretilenler: Yıldızlı Gece, Gece Devriyesi, Dünyevi Zevkler Bahçesi.
- Uygulama: yuvarlanankayisi-del/gunun-kelimesi, dal `gunun-tablosu-karti` (sürüm 10):
  iki kart, geçiş animasyonu, detay turu, parmağı izleyen bordo tozlar.
  Telefon boyutunda tarayıcıda denendi; gerçek telefonda denenmedi.

## Sırada
1. Metinlerde Türkçe karakter eksik: uret.py komutlarını düzelt, 3 tabloyu yeniden üret.
2. İnci Küpeli Kız küçük kutu yüzünden atlandı: küçük kutuları elemek yerine büyüt.
3. Metinler düzelince dalı `main`e birleştir (kullanıcı onay verdi).
   DİKKAT: uygulama güncellemeyi main'deki index.html'den kendiliğinden kurar.
4. Sonra: ilk 10 tabloyu kullanıcıyla gözden geçir. Bildirim (yeni APK) en sona.
