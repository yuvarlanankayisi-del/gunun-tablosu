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

## Güncel durum (yayınlandı)
- 8 tablo üretildi, metinler Türkçe karakterli. Küçük kutular artık büyütülüyor.
- Uygulama sürüm 11 `main`e gönderildi (toz ayarı ve akıcı geçiş); telefon güncellemeyi kendisi kurar.

## Sırada
1. Telefonda dene: kart geçişi, tozlar, detay turu, müzik.
2. 8 tabloyu kullanıcıyla gözden geçir (hepsinde onaylandi=false).
3. Kalan 2 tablo: Sodom ve Gomore, Kaplumbağa Terbiyecisi. Sonra listeyi büyüt.
4. Bildirim (yeni APK) en sona.

## Otomatik liste doldurma (26.12.2026)
- Üretilmemiş tablo 10'un altına inince gece çalışması yeni tablolar bulup tools/liste.json'a ekler.
- Sahte yanıtlarla denendi; gerçek Gemini ve Vikipedi ile henüz denenmedi.

- Uygulama sürüm 15 main dalında: daha küçülen kart geçişi, müzik seçimi, ayrı geçmiş/favoriler. Telefonda denenmedi.
