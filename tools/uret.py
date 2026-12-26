#!/usr/bin/env python3
"""Gunun Tablosu uretici.

Her tablo icin:
  1. Vikipedi'den tablo maddesini ve resmini bulur,
  2. Wikimedia Commons'tan lisansi kontrol eder (sadece kamu malu) ve 1600 px resmi indirir,
  3. Gemini'ye resmi + madde metnini verip Turkce hikaye ve detaylari (kutu koordinatlariyla) ister,
  4. Her detayi, kirpilmis resme tekrar bakarak dogrulatir; uymayani eler,
  5. tablolar/<id>/ klasorune tablo.json ve resim.jpg yazar, tablolar/index.json'u gunceller.
"""
import base64
import io
import json
import os
import re
import sys
import time
import urllib.parse

import requests
from PIL import Image

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CIKTI = os.path.join(KOK, "tablolar")
UA = "gunun-tablosu/1.0 (https://github.com/yuvarlanankayisi-del/gunun-tablosu; kisisel sanat uygulamasi) python-requests"
API = "https://generativelanguage.googleapis.com/v1beta"
MODEL = os.environ.get("GEMINI_MODEL") or "gemini-pro-latest"
KEY = os.environ.get("GEMINI_API_KEY", "")
ADET = int(os.environ.get("ADET") or 3)
MAX_KENAR = 1600
MIN_KUTU = 80  # 0-1000 olcekte en az %8
LISTE = os.path.join(KOK, "tools", "liste.json")
LISTE_ALT_SINIR = 10  # uretilmemis tablo bunun altina inerse liste doldurulur


def log(*a):
    print(*a, flush=True)


# ---------------------------------------------------------------- ag yardimcilari
def get(url, **kw):
    kw.setdefault("timeout", 60)
    h = kw.pop("headers", {})
    h["User-Agent"] = UA
    for deneme in range(5):
        try:
            time.sleep(1.5)
            r = requests.get(url, headers=h, **kw)
            if r.status_code in (429, 500, 502, 503):
                raise RuntimeError("HTTP %d" % r.status_code)
            r.raise_for_status()
            return r
        except Exception as e:
            if deneme == 4:
                raise
            bekle = 8 * (2 ** deneme)
            log("  ag hatasi (%s), %d sn sonra tekrar..." % (e, bekle))
            time.sleep(bekle)


def get_json(url, params=None):
    return get(url, params=params).json()


# ---------------------------------------------------------------- Vikipedi / Commons
def wiki_sayfa(baslik):
    d = get_json(
        "https://en.wikipedia.org/w/api.php",
        {
            "action": "query", "format": "json", "formatversion": 2, "redirects": 1,
            "titles": baslik, "prop": "pageimages|extracts", "piprop": "original",
            "explaintext": 1, "exlimit": 1,
        },
    )
    sayfalar = d.get("query", {}).get("pages", [])
    if not sayfalar or sayfalar[0].get("missing"):
        return None
    return sayfalar[0]


def wiki_bul(kayit):
    s = wiki_sayfa(kayit["wiki"])
    if not s or not s.get("original"):
        log("  Vikipedi basligi bulunamadi, aramaya geciliyor:", kayit["ara"])
        d = get_json(
            "https://en.wikipedia.org/w/api.php",
            {"action": "query", "format": "json", "formatversion": 2,
             "list": "search", "srsearch": kayit["ara"], "srlimit": 3},
        )
        for sonuc in d.get("query", {}).get("search", []):
            s = wiki_sayfa(sonuc["title"])
            if s and s.get("original"):
                log("  arama sonucu:", s["title"])
                break
        else:
            return None
    return s


def imageinfo_sor(site, dosya):
    d = get_json(
        site,
        {"action": "query", "format": "json", "formatversion": 2, "redirects": 1,
         "titles": "File:" + dosya, "prop": "imageinfo",
         "iiprop": "url|extmetadata|size", "iiurlwidth": MAX_KENAR},
    )
    sayfalar = d.get("query", {}).get("pages", [])
    if sayfalar:
        ii = (sayfalar[0].get("imageinfo") or [None])[0]
        if ii:
            return ii
    log("  %s bos dondu: %s" % (site.split("/")[2], json.dumps(d, ensure_ascii=False)[:350]))
    return None


def commons_bilgi(resim_url):
    yol = urllib.parse.urlparse(resim_url).path  # ?utm_... gibi ekleri at
    dosya = urllib.parse.unquote(yol.rsplit("/", 1)[1]).replace("_", " ")
    ii = imageinfo_sor("https://commons.wikimedia.org/w/api.php", dosya)
    if not ii:
        ii = imageinfo_sor("https://en.wikipedia.org/w/api.php", dosya)
    if not ii:
        log("  dosya adi:", dosya, "| kaynak url:", resim_url)
        return None
    meta = ii.get("extmetadata", {})
    lisans = (meta.get("LicenseShortName", {}).get("value") or "") + " | " + (
        meta.get("UsageTerms", {}).get("value") or "")
    return {
        "dosya": dosya,
        "sayfa": "https://commons.wikimedia.org/wiki/File:" + urllib.parse.quote(dosya.replace(" ", "_")),
        "indir": ii.get("thumburl") or ii["url"],
        "lisans": lisans.strip(" |"),
        "kamu_malu": bool(re.search(r"public domain|^pd|\bpd-|cc0|cc-zero|\bpd\b", lisans, re.I)),
    }


def resmi_indir(url):
    r = get(url, timeout=120)
    im = Image.open(io.BytesIO(r.content))
    im = im.convert("RGB")
    im.thumbnail((MAX_KENAR, MAX_KENAR))
    return im


def jpeg_bytes(im, kalite=88):
    b = io.BytesIO()
    im.save(b, "JPEG", quality=kalite, optimize=True)
    return b.getvalue()


# ---------------------------------------------------------------- Gemini
def gemini(parcalar, sema, sicaklik=0.3):
    govde = {
        "contents": [{"parts": parcalar}],
        "generationConfig": {
            "temperature": sicaklik,
            "responseMimeType": "application/json",
            "responseSchema": sema,
        },
    }
    url = "%s/models/%s:generateContent" % (API, MODEL)
    for deneme in range(5):
        r = requests.post(url, json=govde, timeout=300,
                          headers={"x-goog-api-key": KEY, "User-Agent": UA})
        if r.status_code in (429, 500, 503):
            bekle = 10 * (deneme + 1)
            log("  Gemini mesgul (%d), %d sn bekleniyor..." % (r.status_code, bekle))
            time.sleep(bekle)
            continue
        if r.status_code == 404:
            log("  404 cevabi:", r.text[:300])
            modelleri_yaz()
            raise RuntimeError("Model bulunamadi: %s" % MODEL)
        if r.status_code != 200:
            raise RuntimeError("Gemini hatasi %d: %s" % (r.status_code, r.text[:400]))
        d = r.json()
        try:
            metin = d["candidates"][0]["content"]["parts"][0]["text"]
        except Exception:
            raise RuntimeError("Gemini bos yanit verdi: %s" % json.dumps(d)[:400])
        return json.loads(metin)
    raise RuntimeError("Gemini cevap vermedi")


def modelleri_yaz():
    try:
        r = requests.get(API + "/models", headers={"x-goog-api-key": KEY}, timeout=60,
                         params={"pageSize": 200})
        adlar = [m["name"].split("/")[-1] for m in r.json().get("models", [])
                 if "generateContent" in m.get("supportedGenerationMethods", [])]
        log("Kullanilabilir modeller:", ", ".join(adlar))
        log("GEMINI_MODEL degiskenine bunlardan birini yazin.")
    except Exception as e:
        log("Model listesi alinamadi:", e)


SEMA_ANA = {
    "type": "OBJECT",
    "properties": {
        "ozet": {"type": "STRING"},
        "hikaye": {"type": "STRING"},
        "detaylar": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "baslik": {"type": "STRING"},
                    "metin": {"type": "STRING"},
                    "kutu": {"type": "ARRAY", "items": {"type": "INTEGER"}},
                },
                "required": ["baslik", "metin", "kutu"],
            },
        },
    },
    "required": ["ozet", "hikaye", "detaylar"],
}

SEMA_KONTROL = {
    "type": "OBJECT",
    "properties": {"uyuyor": {"type": "BOOLEAN"}, "neden": {"type": "STRING"}},
    "required": ["uyuyor", "neden"],
}


def tr_temizle(s):
    """Uygulama kurali: Turkce metinde 'â', 'î', 'û' yok."""
    if not isinstance(s, str):
        return s
    for a, b in (("â", "a"), ("Â", "A"), ("î", "i"), ("Î", "İ"), ("û", "u"), ("Û", "U")):
        s = s.replace(a, b)
    return s.strip()


def ana_istem(kayit, s, lisans):
    kaynak_metin = (s.get("extract") or "")[:7000]
    return """Sen bir sanat tarihçisisin. Ekteki resim şu tablodur:
Ad: %s
(Vikipedi başlığı: %s)

Aşağıda bu tablo hakkında Vikipedi maddesinin metni var. Bilgiyi önce buna, sonra yerleşik sanat tarihi bilgisine dayandır.

--- VİKİPEDİ METNİ ---
%s
--- METİN SONU ---

GÖREV: Türkçe yaz. Bir sosyal medya sanat anlatımı gibi, ama doğru ve sade olsun.
1) "ozet": tek cümle. Kim, ne zaman, nerede (müze) ve neyi gösteriyor.
2) "hikaye": 3-4 cümle. Tablonun arka planı, önemi, neden bilinir.
3) "detaylar": 5-7 adet. Resimde GERÇEKTEN GÖRDÜĞÜN ve izleyicinin ilgisini çekecek ayrıntılar.
   - "baslik": 2-4 kelime.
   - "metin": 1-2 kısa cümle, en fazla 230 karakter. O ayrıntının ne olduğunu ve neden önemli ya da ilginç olduğunu söyle.
   - "kutu": [ymin, xmin, ymax, xmax] şeklinde 4 tamsayı, resmin tamamına göre 0 ile 1000 arasında
     (sol üst köşe 0,0; sağ alt köşe 1000,1000). Kutu o ayrıntıyı sıkı ama bağlamıyla birlikte çevrelesin.
     Kutunun yüksekliği de genişliği de en az 100 olsun.
   - Detayları izleyicinin gözünü dolaştıracak sırayla ver.

KURALLAR:
- Resimde görmediğin hiçbir şeyi yazma. Emin değilsen o detayı hiç ekleme.
- Tarih, isim, rakam uydurma. Metinde ve bildiğin doğrularda olmayan bilgiyi yazma.
- Yoruma dayalı bilgiyi ("denir ki", "yorumlanır") diye belirt.
- Türkçe karakterleri (ç, ğ, ı, İ, ö, ş, ü) MUTLAKA kullan. "gokyuzu" değil "gökyüzü" yaz.
- Şapkalı a, i, u harflerini kullanma.""" % (kayit["baslik_tr"], s["title"], kaynak_metin)


def sade(s):
    """Turkce harfleri ASCII'ye indirger; duzeltme baska bir sey degistirmis mi diye karsilastirmak icin."""
    return s.translate(str.maketrans("çğıöşüÇĞİÖŞÜâîûÂÎÛ", "cgiosuCGIOSUaiuAIU"))


def imla_duzelt(t):
    """Eksik Turkce karakterleri ekletir. Harf isareti disinda degisen cevap kabul edilmez."""
    yerler = [(t, "ozet"), (t, "hikaye")] + [(d, a) for d in t["detaylar"] for a in ("baslik", "metin")]
    eski = [o[a] for o, a in yerler]
    istem = (
        "Aşağıdaki JSON listesindeki Türkçe metinlerde bazı harflerin noktaları ve işaretleri eksik "
        "(c/ç, g/ğ, i/ı, I/İ, o/ö, s/ş, u/ü). Yalnızca bu harfleri düzelt. Başka hiçbir şeyi değiştirme, "
        "sırayı ve eleman sayısını koru.\n\n" + json.dumps(eski, ensure_ascii=False)
    )
    yeni = gemini([{"text": istem}], {"type": "ARRAY", "items": {"type": "STRING"}}, sicaklik=0.0)
    if len(yeni) != len(eski):
        log("  imla: eleman sayisi uyusmadi")
        return False
    for (o, a), e, y in zip(yerler, eski, yeni):
        y = tr_temizle(y)
        if sade(y) == sade(e):
            o[a] = y
        else:
            log("  imla: metin degistigi icin atlandi:", e[:50])
    t["imla_duzeltildi"] = True
    return True


def eskileri_duzelt(liste):
    for k in liste:
        yol = os.path.join(CIKTI, k["id"], "tablo.json")
        if not os.path.exists(yol):
            continue
        t = json.load(open(yol, encoding="utf-8"))
        if t.get("imla_duzeltildi"):
            continue
        log("imla duzeltiliyor:", k["id"])
        try:
            if imla_duzelt(t):
                with open(yol, "w", encoding="utf-8") as f:
                    json.dump(t, f, ensure_ascii=False, indent=1)
        except Exception as e:
            log("  HATA (imla %s): %s" % (k["id"], e))
        time.sleep(5)


def kutu_duzelt(k):
    try:
        y1, x1, y2, x2 = [int(v) for v in k]
    except Exception:
        return None
    y1, y2 = max(0, min(y1, y2)), min(1000, max(y1, y2))
    x1, x2 = max(0, min(x1, x2)), min(1000, max(x1, x2))
    if y2 <= y1 or x2 <= x1:
        return None

    def buyut(a, b):
        # kucuk kutuyu elemek yerine ortasindan buyut
        if b - a >= MIN_KUTU:
            return a, b
        a = max(0, min(1000 - MIN_KUTU, (a + b - MIN_KUTU) // 2))
        return a, a + MIN_KUTU

    y1, y2 = buyut(y1, y2)
    x1, x2 = buyut(x1, x2)
    return [y1, x1, y2, x2]


def kirp(im, kutu, pay=0.08):
    w, h = im.size
    y1, x1, y2, x2 = kutu
    bw, bh = (x2 - x1) / 1000 * w, (y2 - y1) / 1000 * h
    sol = max(0, int(x1 / 1000 * w - bw * pay))
    ust = max(0, int(y1 / 1000 * h - bh * pay))
    sag = min(w, int(x2 / 1000 * w + bw * pay))
    alt = min(h, int(y2 / 1000 * h + bh * pay))
    return im.crop((sol, ust, sag, alt))


def dogrula(im, kayit, d):
    kirpik = kirp(im, d["kutu"])
    istem = (
        "Bu görüntü, '%s' adlı tablonun bir parçasıdır. Bir editör şu ayrıntı açıklamasını yazdı:\n"
        "Başlık: %s\nAçıklama: %s\n\n"
        "Sadece bu görüntüye bak. Açıklamada anlatılan şey bu parçada gerçekten görünüyor mu "
        "ve açıklama görüntüyle çelişmiyor mu? Emin değilsen uyuyor=false de. Nedeni Türkçe yaz."
        % (kayit["baslik_tr"], d["baslik"], d["metin"])
    )
    parca = [
        {"text": istem},
        {"inline_data": {"mime_type": "image/jpeg",
                         "data": base64.b64encode(jpeg_bytes(kirpik)).decode()}},
    ]
    return gemini(parca, SEMA_KONTROL, sicaklik=0.0)


# ---------------------------------------------------------------- listeyi doldurma
SEMA_ONERI = {
    "type": "ARRAY",
    "items": {
        "type": "OBJECT",
        "properties": {a: {"type": "STRING"} for a in ("wiki", "baslik_tr", "ressam", "yil")},
        "required": ["wiki", "baslik_tr", "ressam", "yil"],
    },
}


def kimlik(s):
    return re.sub(r"[^a-z0-9]+", "-", sade(s).lower()).strip("-")


def oneri_kontrol(o, idler, basliklar):
    """Oneri gercek, yeni ve kamu malu bir tablo ise liste kaydini, degilse None dondurur."""
    kid = kimlik(o["baslik_tr"])
    if not kid or kid in idler or o["wiki"].lower() in basliklar:
        return None
    s = wiki_sayfa(o["wiki"])  # sadece tam baslik; arama yok, benzer sayfa kabul edilmesin
    if not s or not s.get("original") or s["title"].lower() in basliklar:
        return None
    metin = sade(s.get("extract") or "").lower()
    soyad = sade(o["ressam"]).lower().split()[-1:]
    if "paint" not in metin or not soyad or soyad[0] not in metin:
        return None
    if sade(s["title"]).lower() == sade(o["ressam"]).lower():
        return None  # ressamin kendi maddesi
    c = commons_bilgi(s["original"]["source"])
    if not c or not c["kamu_malu"]:
        return None
    yil = re.search(r"\d{4}", o["yil"])
    return {
        "id": kid, "wiki": s["title"], "ara": "%s %s painting" % (o["ressam"], s["title"]),
        "baslik_tr": tr_temizle(o["baslik_tr"]), "ressam": tr_temizle(o["ressam"]),
        "yil": tr_temizle(o["yil"]) if yil and yil.group() in metin else "",
    }


def liste_doldur(liste):
    bekleyen = sum(not os.path.exists(os.path.join(CIKTI, k["id"], "tablo.json")) for k in liste)
    if bekleyen >= LISTE_ALT_SINIR:
        return
    log("Listede %d tablo kaldi, yeni tablo araniyor..." % bekleyen)
    istem = (
        "Dünya sanat tarihinden 15 ünlü tablo öner. Hepsi kamu malı olsun (ressamı en az 70 yıl önce "
        "ölmüş) ve İngilizce Vikipedi'de kendi maddesi bulunsun. Aşağıdaki listedekileri önerme.\n"
        "wiki: İngilizce Vikipedi madde başlığı (birebir). baslik_tr: Türkçe ad (Türkçe karakterlerle). "
        "ressam: ressamın adı. yil: yapım yılı.\n\nLİSTEDEKİLER:\n"
        + "\n".join(k["wiki"] for k in liste)
    )
    idler = {k["id"] for k in liste}
    basliklar = {k["wiki"].lower() for k in liste}
    eklenen = 0
    for o in gemini([{"text": istem}], SEMA_ONERI, sicaklik=0.9):
        try:
            kayit = oneri_kontrol(o, idler, basliklar)
        except Exception as e:
            log("  oneri kontrol edilemedi:", o.get("wiki"), e)
            continue
        if not kayit:
            log("  elendi:", o.get("wiki"))
            continue
        liste.append(kayit)
        idler.add(kayit["id"])
        basliklar.add(kayit["wiki"].lower())
        eklenen += 1
    if eklenen:
        with open(LISTE, "w", encoding="utf-8") as f:
            json.dump(liste, f, ensure_ascii=False, indent=1)
            f.write("\n")
    log("  listeye %d tablo eklendi" % eklenen)


# ---------------------------------------------------------------- ana is
def index_yaz(liste):
    satirlar = []
    for k in liste:
        yol = os.path.join(CIKTI, k["id"], "tablo.json")
        if not os.path.exists(yol):
            continue
        t = json.load(open(yol, encoding="utf-8"))
        satirlar.append({
            "id": t["id"], "baslik": t["baslik"], "ressam": t["ressam"],
            "yil": t["yil"], "onaylandi": t.get("onaylandi", False),
            "detay_sayisi": len(t["detaylar"]),
        })
    with open(os.path.join(CIKTI, "index.json"), "w", encoding="utf-8") as f:
        json.dump(satirlar, f, ensure_ascii=False, indent=1)


def tek_tablo(kayit):
    log("\n=== %s ===" % kayit["baslik_tr"])
    s = wiki_bul(kayit)
    if not s:
        raise RuntimeError("Vikipedi'de tablo veya resmi bulunamadi")
    c = commons_bilgi(s["original"]["source"])
    if not c:
        raise RuntimeError("Commons dosya bilgisi alinamadi")
    log("  resim:", c["dosya"], "| lisans:", c["lisans"])
    if not c["kamu_malu"]:
        raise RuntimeError("Lisans kamu malu gorunmuyor (%s), atlandi" % c["lisans"])

    im = resmi_indir(c["indir"])
    log("  indirildi: %dx%d" % im.size)

    parca = [
        {"text": ana_istem(kayit, s, c["lisans"])},
        {"inline_data": {"mime_type": "image/jpeg",
                         "data": base64.b64encode(jpeg_bytes(im)).decode()}},
    ]
    sonuc = gemini(parca, SEMA_ANA)

    iyi, elenen = [], []
    for d in sonuc.get("detaylar", []):
        d["baslik"], d["metin"] = tr_temizle(d.get("baslik", "")), tr_temizle(d.get("metin", ""))
        d["kutu"] = kutu_duzelt(d.get("kutu", []))
        if not d["kutu"] or not d["baslik"] or not d["metin"]:
            elenen.append((d.get("baslik"), "gecersiz kutu/metin"))
            continue
        k = dogrula(im, kayit, d)
        time.sleep(1)
        if k.get("uyuyor"):
            iyi.append(d)
        else:
            elenen.append((d["baslik"], k.get("neden", "")))
    log("  detay: %d kabul, %d elendi" % (len(iyi), len(elenen)))
    for b, n in elenen:
        log("    elendi:", b, "->", n)
    if len(iyi) < 3:
        raise RuntimeError("Yeterli dogrulanmis detay yok (%d)" % len(iyi))

    klasor = os.path.join(CIKTI, kayit["id"])
    os.makedirs(klasor, exist_ok=True)
    with open(os.path.join(klasor, "resim.jpg"), "wb") as f:
        f.write(jpeg_bytes(im, 85))

    # ressam ve yil liste.json'dan gelir (modelin uydurmasina birakilmaz)
    tablo = {
        "id": kayit["id"],
        "baslik": kayit["baslik_tr"],
        "baslik_orijinal": s["title"],
        "ressam": kayit.get("ressam", ""),
        "yil": kayit.get("yil", ""),
        "ozet": tr_temizle(sonuc["ozet"]),
        "hikaye": tr_temizle(sonuc["hikaye"]),
        "detaylar": iyi,
        "resim": "resim.jpg",
        "genislik": im.size[0],
        "yukseklik": im.size[1],
        "kaynak": {
            "vikipedi": "https://en.wikipedia.org/wiki/" + urllib.parse.quote(s["title"].replace(" ", "_")),
            "commons": c["sayfa"],
            "lisans": c["lisans"],
        },
        "uretim": {"model": MODEL, "tarih": time.strftime("%Y-%m-%d")},
        "elenen_detaylar": [{"baslik": b, "neden": n} for b, n in elenen],
        "onaylandi": False,
    }
    try:
        imla_duzelt(tablo)
    except Exception as e:
        log("  imla duzeltilemedi:", e)
    with open(os.path.join(klasor, "tablo.json"), "w", encoding="utf-8") as f:
        json.dump(tablo, f, ensure_ascii=False, indent=1)
    log("  yazildi:", klasor)


def main():
    if not KEY:
        log("HATA: GEMINI_API_KEY bulunamadi. Settings > Secrets and variables > Actions altina ekleyin.")
        sys.exit(1)
    liste = json.load(open(LISTE, encoding="utf-8"))
    os.makedirs(CIKTI, exist_ok=True)
    log("Model:", MODEL, "| hedef adet:", ADET)

    eskileri_duzelt(liste)
    try:
        liste_doldur(liste)
    except Exception as e:
        log("  liste doldurulamadi:", e)
    uretilen = denenen = 0
    for kayit in liste:
        if uretilen >= ADET:
            break
        if os.path.exists(os.path.join(CIKTI, kayit["id"], "tablo.json")):
            continue
        denenen += 1
        time.sleep(3)
        try:
            tek_tablo(kayit)
            uretilen += 1
        except Exception as e:
            log("  HATA (%s): %s" % (kayit["id"], e))
    index_yaz(liste)
    log("\nBitti: %d tablo uretildi, %d denendi." % (uretilen, denenen))
    if denenen and not uretilen:
        sys.exit(1)


if __name__ == "__main__":
    main()
