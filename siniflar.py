from __future__ import annotations

import base64
import glob
import hashlib
import html
import io
import os
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Callable, ClassVar, Optional

import cv2
import numpy as np
from fpdf import FPDF
from fpdf.pattern import LinearGradient
from PIL import Image, ImageDraw, ImageFont, UnidentifiedImageError


KATEGORILER: dict[str, dict] = {
    "Çürük şüphesi": {"renk": "#FF7683", "aciklama": "Diş dokusundaki olası lezyon alanları"},
    "Gömülü diş": {"renk": "#9D8AFF", "aciklama": "Konum ve çevre dokularla ilişkili bölgeler"},
    "Kök ucu bulguları": {"renk": "#FFB45B", "aciklama": "Periapikal bölgedeki şüpheli değişiklikler"},
    "Restorasyon / tedavi": {"renk": "#36D7F2", "aciklama": "Dolgu, kanal tedavisi, kaplama ve köprüler"},
    "Diğer bulgular": {"renk": "#55E5BD", "aciklama": "Eksik diş, kök kalıntısı, periodontitis ve diğerleri"},
}
NORMAL_KATEGORI = "Normal"

_KATALOG: dict[str, tuple[str, str, str]] = {
    "caries": ("Çürük", "Çürük şüphesi", "#FF7683"),
    "horizontal impaction": ("Yatay gömülü diş", "Gömülü diş", "#9D8AFF"),
    "distoangular impaction": ("Distoangüler gömülü diş", "Gömülü diş", "#B9ABFF"),
    "unerupted wisdom teeth": ("Sürmemiş 20'lik diş", "Gömülü diş", "#7C6BF2"),
    "apical abscss": ("Kök ucu lezyonu (apse)", "Kök ucu bulguları", "#FFB45B"),
    "filling": ("Dolgu", "Restorasyon / tedavi", "#36D7F2"),
    "rootcanel": ("Kanal tedavisi", "Restorasyon / tedavi", "#4FA3FF"),
    "cap": ("Kaplama (kuron)", "Restorasyon / tedavi", "#8BE6F8"),
    "bridge": ("Köprü", "Restorasyon / tedavi", "#25B8CC"),
    "missing teeth": ("Eksik diş", "Diğer bulgular", "#55E5BD"),
    "bdr": ("Kök kalıntısı", "Diğer bulgular", "#F59E7B"),
    "periodontities": ("Periodontitis", "Diğer bulgular", "#F28CCB"),
    "mixed dentition": ("Karma dişlenme", "Diğer bulgular", "#A8E26B"),
    "normal teeth": ("Normal diş", NORMAL_KATEGORI, "#8FA6BF"),
}


def tum_bulgular() -> list[tuple[str, str]]:
    sira = list(KATEGORILER) + [NORMAL_KATEGORI]
    liste = [(ad, kat) for ad, kat, _ in _KATALOG.values()]
    return sorted(liste, key=lambda x: (sira.index(x[1]), x[0]))


def sinif_bilgisi(ham_ad: str) -> tuple[str, str, str]:
    anahtar = ham_ad.strip().lower().replace("_", " ")
    return _KATALOG.get(anahtar, (ham_ad, "Diğer bulgular", "#55E5BD"))


def _hex_rgb(renk: str) -> tuple[int, int, int]:
    return tuple(int(renk[i:i + 2], 16) for i in (1, 3, 5))


def font_yukle(boyut: int) -> ImageFont.ImageFont:
    adaylar = [
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
        "/Library/Fonts/Arial Bold.ttf",
        "C:/Windows/Fonts/arialbd.ttf",
        "/root/.config/Ultralytics/Arial.ttf",
        "/Library/Fonts/Arial.ttf",
    ]
    adaylar += glob.glob(os.path.expanduser("~/Library/Application Support/Ultralytics/Arial.ttf"))
    for yol in adaylar:
        if os.path.exists(yol):
            try:
                return ImageFont.truetype(yol, boyut)
            except OSError:
                continue
    try:
        return ImageFont.load_default(size=boyut)
    except TypeError:
        return ImageFont.load_default()


class HataTuru(Enum):
    DESTEKLENMEYEN_DOSYA = "Desteklenmeyen dosya"
    DUSUK_KALITE = "Düşük kaliteli görüntü"
    ANALIZ_BASARISIZ = "Analiz başarısızlığı"
    YETKI_YOK = "Yetkisiz işlem"
    MODEL_YOK = "Model bulunamadı"
    PDF_OLUSTURULAMADI = "PDF oluşturulamadı"
    MODEL_UYUMSUZ = "Model yüklenemedi"


class DentaVisionHatasi(Exception):

    def __init__(self, hataTuru: HataTuru, mesaj: str, seviye: str = "hata"):
        super().__init__(mesaj)
        self.hataTuru = hataTuru
        self.mesaj = mesaj
        self.seviye = seviye


class HataYoneticisi:

    def __init__(self):
        self.kayitlar: list[DentaVisionHatasi] = []

    def bildir(self, hataTuru: HataTuru, mesaj: str, seviye: str = "uyari") -> DentaVisionHatasi:
        hata = DentaVisionHatasi(hataTuru, mesaj, seviye)
        self.kayitlar.append(hata)
        return hata

    def hataYakala(self, islem: Callable, hataTuru: HataTuru = HataTuru.ANALIZ_BASARISIZ,
                   mesaj: str = "İşlem tamamlanamadı."):
        try:
            return islem(), None
        except DentaVisionHatasi as h:
            self.kayitlar.append(h)
            return None, h
        except Exception as e:
            h = DentaVisionHatasi(hataTuru, f"{mesaj} Teknik ayrıntı: {type(e).__name__}: {e}")
            self.kayitlar.append(h)
            return None, h

    @property
    def uyarilar(self) -> list[DentaVisionHatasi]:
        return [k for k in self.kayitlar if k.seviye == "uyari"]


@dataclass
class Kullanici:
    ad: str = "Diş hekimi"
    rol: str = "Diş hekimi"

    YETKILER: ClassVar[dict[str, set[str]]] = {
        "Diş hekimi": {"rontgen_yukle", "analiz_baslat", "bulgulari_goruntule", "rapor_olustur"},
        "Misafir": {"rontgen_yukle", "bulgulari_goruntule"},
    }

    def yetkiKontrol(self, islem: str) -> bool:
        return islem in self.YETKILER.get(self.rol, set())


class Rontgen:
    UZANTILAR: ClassVar[set[str]] = {".jpg", ".jpeg", ".png", ".bmp"}
    FORMATLAR: ClassVar[set[str]] = {"JPEG", "PNG", "BMP", "MPO"}
    MAX_BOYUT_MB: ClassVar[float] = 25.0
    MAX_PIKSEL: ClassVar[int] = 40_000_000
    MIN_KENAR_PX: ClassVar[int] = 300
    BULANIKLIK_ESIGI: ClassVar[float] = 12.0
    RENK_ESIGI: ClassVar[float] = 12.0

    def __init__(self, dosyaYolu: str, veri: Optional[bytes] = None, gorunen_ad: Optional[str] = None):
        self.dosyaYolu = dosyaYolu
        self.ad = gorunen_ad or Path(dosyaYolu).name
        self._veri = veri
        self.format: Optional[str] = None
        self.goruntu: Optional[Image.Image] = None

    def yukle(self) -> "Rontgen":
        uzanti = Path(self.dosyaYolu).suffix.lower()
        if uzanti not in self.UZANTILAR:
            raise DentaVisionHatasi(
                HataTuru.DESTEKLENMEYEN_DOSYA,
                f"'{uzanti or 'uzantısız'}' dosya türü desteklenmiyor. "
                f"Lütfen JPG, PNG veya BMP formatında bir röntgen yükleyin.")
        if self._veri is None:
            with open(self.dosyaYolu, "rb") as f:
                self._veri = f.read()
        boyut_mb = len(self._veri) / 1e6
        if boyut_mb > self.MAX_BOYUT_MB:
            raise DentaVisionHatasi(
                HataTuru.DESTEKLENMEYEN_DOSYA,
                f"Dosya çok büyük ({boyut_mb:.1f} MB). En fazla {self.MAX_BOYUT_MB:.0f} MB yükleyebilirsiniz.")
        try:
            img = Image.open(io.BytesIO(self._veri))
            gercek_format, (w, h) = img.format, img.size
        except Image.DecompressionBombError:
            raise DentaVisionHatasi(
                HataTuru.DESTEKLENMEYEN_DOSYA,
                f"Görüntünün çözünürlüğü çok yüksek. En fazla {self.MAX_PIKSEL // 1_000_000} megapiksel yükleyebilirsiniz.")
        except (UnidentifiedImageError, OSError, SyntaxError, ValueError):
            raise DentaVisionHatasi(
                HataTuru.DESTEKLENMEYEN_DOSYA,
                "Dosya açılamadı. Dosya bozuk olabilir veya gerçekten bir görüntü dosyası değil.")
        if gercek_format not in self.FORMATLAR:
            raise DentaVisionHatasi(
                HataTuru.DESTEKLENMEYEN_DOSYA,
                f"Dosyanın gerçek formatı {gercek_format}. Uzantısı değiştirilmiş dosyalar kabul edilmez; "
                f"lütfen JPG, PNG veya BMP formatında bir röntgen yükleyin.")
        if w * h > self.MAX_PIKSEL:
            raise DentaVisionHatasi(
                HataTuru.DESTEKLENMEYEN_DOSYA,
                f"Görüntünün çözünürlüğü çok yüksek ({w}×{h}). "
                f"En fazla {self.MAX_PIKSEL // 1_000_000} megapiksel yükleyebilirsiniz.")
        try:
            self.goruntu = img.convert("RGB")
            self.format = gercek_format
        except (OSError, SyntaxError, ValueError):
            raise DentaVisionHatasi(
                HataTuru.DESTEKLENMEYEN_DOSYA,
                "Dosya açılamadı. Dosya bozuk olabilir veya gerçekten bir görüntü dosyası değil.")
        return self

    def dogrula(self, hataYoneticisi: Optional[HataYoneticisi] = None) -> list[dict]:
        if self.goruntu is None:
            self.yukle()
        hy = hataYoneticisi or HataYoneticisi()
        k: list[dict] = []

        k.append({"kontrol": "Dosya formatı", "durum": "ok",
                  "detay": f"{self.format or Path(self.dosyaYolu).suffix.upper().strip('.')} · "
                           f"{len(self._veri) / 1e6:.2f} MB"})

        w, h = self.goruntu.size
        if min(w, h) < self.MIN_KENAR_PX:
            hy.bildir(HataTuru.DUSUK_KALITE,
                      f"Çözünürlük düşük ({w}×{h}). Sonuçlar güvenilir olmayabilir.")
            k.append({"kontrol": "Çözünürlük", "durum": "uyari", "detay": f"{w}×{h} piksel (düşük)"})
        else:
            k.append({"kontrol": "Çözünürlük", "durum": "ok", "detay": f"{w}×{h} piksel"})

        gri = np.array(self.goruntu.convert("L"))
        olcek = 640 / max(gri.shape)
        if olcek < 1:
            gri = cv2.resize(gri, None, fx=olcek, fy=olcek, interpolation=cv2.INTER_AREA)
        keskinlik = float(cv2.Laplacian(gri, cv2.CV_64F).var())
        if keskinlik < self.BULANIKLIK_ESIGI:
            hy.bildir(HataTuru.DUSUK_KALITE,
                      f"Görüntü bulanık görünüyor (keskinlik {keskinlik:.0f}). Sonuçlar için dikkatli olun.")
            k.append({"kontrol": "Netlik", "durum": "uyari", "detay": f"Bulanık (skor {keskinlik:.0f})"})
        else:
            k.append({"kontrol": "Netlik", "durum": "ok", "detay": f"Yeterli (skor {keskinlik:.0f})"})

        rgb = np.asarray(self.goruntu, dtype=np.int16)
        renk_farki = float(np.mean(np.abs(rgb[..., 0] - rgb[..., 1])) +
                           np.mean(np.abs(rgb[..., 1] - rgb[..., 2])))
        if renk_farki > self.RENK_ESIGI:
            hy.bildir(HataTuru.DUSUK_KALITE,
                      "Görüntü renkli. Panoramik röntgenler genellikle gri tonludur; "
                      "doğru dosyayı yüklediğinizden emin olun.")
            k.append({"kontrol": "Röntgen görünümü", "durum": "uyari", "detay": "Renkli görüntü"})
        else:
            k.append({"kontrol": "Röntgen görünümü", "durum": "ok", "detay": "Gri tonlu"})

        return k

    @property
    def kimlik(self) -> str:
        return hashlib.sha1(self._veri or b"").hexdigest()[:12]


@dataclass
class Bulgu:
    tur: str
    konum: tuple[int, int, int, int]
    skor: float
    no: int = 0

    @property
    def ad(self) -> str:
        return sinif_bilgisi(self.tur)[0]

    @property
    def kategori(self) -> str:
        return sinif_bilgisi(self.tur)[1]

    @property
    def renk(self) -> str:
        return sinif_bilgisi(self.tur)[2]

    @property
    def yuzde(self) -> str:
        return f"%{self.skor * 100:.1f}".replace(".", ",")

    @property
    def guvenDuzeyi(self) -> str:
        if self.skor >= 0.60:
            return "Yüksek"
        if self.skor >= 0.40:
            return "Orta"
        return "Düşük"

    def gorsellestir(self, tuval: Image.Image, katman: Optional[ImageDraw.ImageDraw], etiket_stili: str,
                     font: ImageFont.ImageFont, dolu_alanlar: list[tuple[int, int, int, int]]) -> None:
        W, H = tuval.size
        x1, y1, x2, y2 = self.konum
        r, g, b = _hex_rgb(self.renk)
        lw = max(2, round(min(W, H) / 320))
        if katman is not None:
            katman.rectangle([x1, y1, x2, y2], fill=(r, g, b, 38), outline=(r, g, b, 255), width=lw)
        if etiket_stili == "yok":
            return

        ciz = ImageDraw.Draw(tuval)
        pad = max(3, lw + 1)

        def kutu_boyutu(metin):
            sol, ust, sag, alt = ciz.textbbox((0, 0), metin, font=font)
            return sag - sol + 2 * pad, alt - ust + 2 * pad, sol, ust

        kendi = (x1, y1, x2, y2)

        def cakisiyor(a):
            return any(not (a[2] <= d[0] or a[0] >= d[2] or a[3] <= d[1] or a[1] >= d[3])
                       for d in dolu_alanlar if tuple(d) != kendi)

        def yerlestir(metin, adaylar):
            tw, th, ox, oy = kutu_boyutu(metin)
            for (ax, ay) in adaylar(tw, th):
                ax = int(min(max(ax, 0), W - tw))
                ay = int(min(max(ay, 0), H - th))
                alan = (ax, ay, ax + tw, ay + th)
                if not cakisiyor(alan):
                    return alan, ox, oy
            return None, ox, oy

        def ciz_etiket(alan, metin, ox, oy, baglanti=False):
            if baglanti:
                ex, ey = (alan[0] + alan[2]) / 2, (alan[1] + alan[3]) / 2
                kx, ky = min(max(ex, x1), x2), min(max(ey, y1), y2)
                ciz.line([(ex, ey), (kx, ky)], fill=(r, g, b), width=max(2, lw - 1))
            ciz.rounded_rectangle(alan, radius=pad, fill=(r, g, b))
            ciz.text((alan[0] + pad - ox, alan[1] + pad - oy), metin, font=font, fill=(8, 22, 44))
            dolu_alanlar.append(alan)

        if etiket_stili == "ad":
            metin = f"{self.no}  {self.ad}  {self.yuzde}"
            alan, ox, oy = yerlestir(metin, lambda tw, th: [
                (x1, y1 - th - 1), (x2 - tw, y1 - th - 1), (x1, y2 + 1), (x2 - tw, y2 + 1),
                (x2 + 3, y1), (x1 - tw - 3, y1)])
            if alan is not None:
                ciz_etiket(alan, metin, ox, oy)
                return

        metin = str(self.no)
        alan, ox, oy = yerlestir(metin, lambda tw, th: [
            (x1 + lw, y1 + lw), (x1, y1 - th - 1), (x2 - tw - lw, y1 + lw), (x1, y2 + 1),
            (x2 + 3, y1), (x1 - tw - 3, y1), (x1 + lw, y2 - th - lw), (x2 + 3, y2 - th)])
        if alan is not None:
            ciz_etiket(alan, metin, ox, oy)
            return
        tw, th, ox, oy = kutu_boyutu(metin)
        cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
        for adim in range(1, 9):
            yaricap = adim * max(tw, th) * 0.9
            adaylar = [(cx + dx * yaricap - tw / 2, cy + dy * yaricap - th / 2)
                       for dx, dy in [(0, -1), (1, -1), (1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1)]]
            alan, ox, oy = yerlestir(metin, lambda _tw, _th, a=adaylar: a)
            if alan is not None:
                ciz_etiket(alan, metin, ox, oy, baglanti=True)
                return
        ciz_etiket((x1 + lw, y1 + lw, x1 + lw + tw, y1 + lw + th), metin, ox, oy)


def isaretli_goruntu(goruntu: Image.Image, bulgular: list[Bulgu], etiket_stili: str = "numara") -> Image.Image:
    taban = goruntu.convert("RGBA")
    katman = Image.new("RGBA", taban.size, (0, 0, 0, 0))
    katman_ciz = ImageDraw.Draw(katman)
    font = font_yukle(max(13, round(min(taban.size) / 38)))
    sirali = sorted(bulgular, key=lambda b: -b.skor)
    for b in sirali:
        b.gorsellestir(taban, katman_ciz, "yok", font, [])
    birlesik = Image.alpha_composite(taban, katman).convert("RGB")
    dolu: list = [tuple(b.konum) for b in sirali]
    for b in sirali:
        b.gorsellestir(birlesik, None, etiket_stili, font, dolu)
    return birlesik


class AnalizServisi:

    IOU_ESIGI: ClassVar[float] = 0.50

    def __init__(self, model_yolu: str):
        self.model_yolu = model_yolu
        self.model = None

    def modeliYukle(self) -> "AnalizServisi":
        if not os.path.exists(self.model_yolu):
            raise DentaVisionHatasi(
                HataTuru.MODEL_YOK,
                "Eğitilmiş model (best.pt) bulunamadı. best.pt dosyasını app.py ile aynı klasöre koyun.")
        try:
            from ultralytics import YOLO
            model = YOLO(self.model_yolu)
            siniflar = {ad.strip().lower() for ad in model.names.values()}
        except Exception as e:
            raise DentaVisionHatasi(
                HataTuru.MODEL_UYUMSUZ,
                f"best.pt dosyası açılamadı. Dosya bozuk, eksik veya uyumsuz olabilir. ({type(e).__name__})")
        if model.task != "detect" or siniflar != set(_KATALOG):
            raise DentaVisionHatasi(
                HataTuru.MODEL_UYUMSUZ,
                "best.pt bu uygulama için eğitilmiş 14 sınıflı DentaVision modeli değil.")
        self.model = model
        return self

    @property
    def sinif_adlari(self) -> dict[int, str]:
        return dict(self.model.names) if self.model is not None else {}

    def sinif_kimlikleri(self, secili_bulgular: list[str]) -> list[int]:
        secili = set(secili_bulgular)
        return [i for i, ad in self.sinif_adlari.items() if sinif_bilgisi(ad)[0] in secili]

    def analizEt(self, rontgen: Rontgen, guven: float = 0.30, cakisma_temizle: bool = True,
                 secili_bulgular: Optional[list[str]] = None) -> list[Bulgu]:
        if self.model is None:
            self.modeliYukle()
        if rontgen.goruntu is None:
            rontgen.yukle()
        if secili_bulgular is None:
            secili_bulgular = [ad for ad, kat in tum_bulgular() if kat != NORMAL_KATEGORI]
        kimlikler = self.sinif_kimlikleri(secili_bulgular)
        if not kimlikler:
            return []
        sonuc = self.model.predict(rontgen.goruntu, conf=guven, iou=self.IOU_ESIGI, classes=kimlikler,
                                   agnostic_nms=cakisma_temizle, verbose=False)[0]
        return self.sonuclariIsle(sonuc)

    def sonuclariIsle(self, sonuc) -> list[Bulgu]:
        kutular = sonuc.boxes
        if kutular is None or len(kutular) == 0:
            return []
        xyxy, guven, sinif = (_np(kutular.xyxy), _np(kutular.conf), _np(kutular.cls))
        adlar = sonuc.names
        bulgular = [Bulgu(tur=adlar[int(c)], konum=tuple(int(round(v)) for v in kutu), skor=float(s))
                    for kutu, s, c in zip(xyxy, guven, sinif)]
        bulgular.sort(key=lambda b: -b.skor)
        for n, b in enumerate(bulgular, 1):
            b.no = n
        return bulgular


def _np(x) -> np.ndarray:
    return x.cpu().numpy() if hasattr(x, "cpu") else np.asarray(x)


@dataclass
class Rapor:
    bulgular: list[Bulgu]
    rontgen_adi: str
    kullanici: Kullanici
    isaretli_png: bytes
    hasta_adi: str = ""
    model_bilgisi: str = "YOLOv8s · 14 sınıfla eğitildi, 13 bulgu sınıfı gösterilir"
    guven_esigi: float = 0.30
    tarih: datetime = field(default_factory=datetime.now)

    def ozet(self) -> dict[str, int]:
        sayim: dict[str, int] = {}
        for b in self.bulgular:
            sayim[b.kategori] = sayim.get(b.kategori, 0) + 1
        return sayim

    def dosyaAdi(self, uzanti: str = "html") -> str:
        cevir = str.maketrans("çÇğĞıİöÖşŞüÜâÂ", "cCgGiIoOsSuUaA")
        ad = (self.hasta_adi.strip() or "Hasta").translate(cevir)
        ad = "_".join("".join(c if c.isalnum() else " " for c in ad).split()) or "Hasta"
        return f"DentaVision_Rapor_{ad}_{self.tarih:%d-%m-%Y}.{uzanti}"

    def olustur(self) -> str:
        e = html.escape
        resim = base64.b64encode(self.isaretli_png).decode()
        ozet = self.ozet()
        ozet_html = "".join(
            f'<div class="oz"><span class="nok" style="background:{KATEGORILER.get(k, {"renk": "#8FA6BF"})["renk"]}">'
            f'</span><b>{v}</b> {e(k)}</div>' for k, v in ozet.items()) or "<p>Bulgu tespit edilmedi. Bu sonuç, bulgu olmadığı veya hastanın sağlıklı olduğu anlamına gelmez.</p>"
        satir_html = "".join(
            f"<tr><td>{b.no}</td><td><span class='nok' style='background:{b.renk}'></span>{e(b.ad)}</td>"
            f"<td>{e(b.kategori)}</td><td>{b.yuzde}</td>"
            f"<td class='d-{b.guvenDuzeyi.lower()}'>{b.guvenDuzeyi}</td></tr>" for b in self.bulgular)
        tablo_html = ("<table><tr><th>No</th><th>Bulgu</th><th>Kategori</th><th>Güven skoru</th><th>Düzey</th></tr>"
                      f"{satir_html}</table>" if self.bulgular else "<p>Listelenecek bulgu yok.</p>")
        dusuk = sum(1 for b in self.bulgular if b.guvenDuzeyi == "Düşük")
        dusuk_not = (f"<p class='uyari'>⚠ {dusuk} bulgu düşük güvenle tespit edildi; "
                     f"bu bulgular kesin değildir ve hekim tarafından dikkatle değerlendirilmelidir.</p>"
                     if dusuk else "")
        return f"""<!DOCTYPE html>
<html lang="tr"><head><meta charset="utf-8"><title>DentaVision AI Raporu · {e(self.hasta_adi.strip() or self.rontgen_adi)}</title>
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&family=Plus+Jakarta+Sans:wght@700;800&display=swap');
body{{font-family:Inter,Segoe UI,Arial,sans-serif;color:#0A2040;margin:0;background:#EEF4FA;-webkit-font-smoothing:antialiased}}
.sayfa{{max-width:900px;margin:24px auto;background:#fff;border-radius:18px;overflow:hidden;box-shadow:0 10px 34px rgba(10,32,64,.14)}}
.bas{{background:linear-gradient(120deg,#0A2040,#0D5690);color:#fff;padding:30px 36px}}
.bas small{{color:#36D7F2;letter-spacing:2.5px;font-weight:800;font-size:12px}}
.bas h1{{margin:8px 0 6px;font-family:'Plus Jakarta Sans',Inter,sans-serif;font-size:36px;font-weight:800;letter-spacing:-1px}}
.bas h1 span{{color:#36D7F2}} .bas p{{margin:0;color:#D6F3FF;font-size:15px;font-weight:500}}
.ic{{padding:28px 36px}}
h2{{font-family:'Plus Jakarta Sans',Inter,sans-serif;font-size:17px;font-weight:800;letter-spacing:.3px;color:#0A2040;
margin:26px 0 12px;padding-left:10px;border-left:4px solid #36D7F2}}
.bilgi{{display:grid;grid-template-columns:repeat(4,1fr);gap:10px}}
.bilgi div{{background:#F1F7FC;border:1px solid #DCE8F2;border-radius:12px;padding:12px 14px;font-size:12px;font-weight:600;
color:#4A6580;text-transform:uppercase;letter-spacing:.6px}}
.bilgi b{{display:block;color:#0A2040;font-size:15px;font-weight:800;margin-top:4px;text-transform:none;letter-spacing:0}}
img{{width:100%;border-radius:12px;border:1px solid #D7E4EF}}
.ozet{{display:flex;flex-wrap:wrap;gap:8px}}
.oz{{background:#F1F7FC;border:1px solid #DCE8F2;border-radius:999px;padding:8px 14px;font-size:14px;font-weight:600}}
.oz b{{font-size:16px;font-weight:800}}
.nok{{display:inline-block;width:11px;height:11px;border-radius:3px;margin-right:8px}}
table{{width:100%;border-collapse:collapse;font-size:14.5px}}
th{{text-align:left;background:#0A2040;color:#fff;padding:11px 12px;font-weight:700;font-size:13px;letter-spacing:.4px}}
td{{padding:11px 12px;border-bottom:1px solid #E3ECF4;font-weight:600;color:#0A2040}}
tr:nth-child(even) td{{background:#F8FBFE}}
.d-yüksek{{color:#0F8A6A;font-weight:800}} .d-orta{{color:#B7791F;font-weight:800}} .d-düşük{{color:#C53040;font-weight:800}}
.uyari{{background:#FFF4E5;border-left:4px solid #FFB45B;padding:12px 16px;border-radius:8px;font-size:14px;font-weight:600;margin-top:14px}}
.yasal{{background:#F1F7FC;border-radius:12px;padding:14px 16px;font-size:13px;color:#33506B;margin-top:24px;line-height:1.6}}
.imza{{display:flex;justify-content:space-between;margin-top:36px;font-size:13px;font-weight:700;color:#33506B}}
.imza div{{border-top:2px solid #AAC5D7;padding-top:8px;width:40%}}
@media print{{body{{background:#fff}} .sayfa{{box-shadow:none;margin:0}}}}
</style></head><body><div class="sayfa">
<div class="bas"><small>ÖN DEĞERLENDİRME RAPORU</small><h1>DentaVision <span>AI</span></h1>
<p>Yapay zekâ destekli diş röntgeni analiz sistemi</p></div>
<div class="ic">
<div class="bilgi">
<div>Hasta<b>{e(self.hasta_adi.strip() or "Belirtilmedi")}</b></div>
<div>Hekim<b>{e(self.kullanici.ad.strip() or "Belirtilmedi")}</b></div>
<div>Tarih<b>{self.tarih.strftime('%d.%m.%Y %H:%M')}</b></div>
<div>Röntgen<b>{e(self.rontgen_adi)}</b></div></div>
<h2>İşaretli röntgen</h2><img src="data:image/png;base64,{resim}" alt="İşaretli röntgen">
<h2>Özet</h2><div class="ozet">{ozet_html}</div>
<h2>Bulgular ({len(self.bulgular)})</h2>
{tablo_html}
{dusuk_not}
<div class="yasal"><b>Model:</b> {e(self.model_bilgisi)} · <b>Güven eşiği:</b> {f'{self.guven_esigi:.2f}'.replace('.', ',')}<br><br>
Bu rapor yapay zekâ tarafından üretilmiş bir <b>ön değerlendirmedir</b>; kesin tanı içermez.
Güven skoru modelin kendi tahminine verdiği puandır; hastalık olasılığı değildir.
Tespit edilmeyen bulgular mevcut olabilir. Nihai klinik değerlendirme hekime aittir.
Akademik prototip; klinik kullanım için bağımsız doğrulama gerekir.</div>
<div class="imza"><div>Hekim değerlendirmesi</div><div>İmza</div></div>
</div></div></body></html>"""

    def pdfOlustur(self) -> bytes:
        return _RaporPDF(self).uret()


class _RaporPDF(FPDF):
    KENAR: ClassVar[float] = 14.0
    ALT_SINIR: ClassVar[float] = 283.0
    SATIR: ClassVar[float] = 7.6
    MIN_RESIM: ClassVar[float] = 70.0
    GORUNMEZ: ClassVar[str] = "\u200c\u200d\u200e\u200f\ufe0e\ufe0f\U0001f3fb\U0001f3fc\U0001f3fd\U0001f3fe\U0001f3ff"
    SUTUNLAR: ClassVar[list[tuple[str, float]]] = [
        ("No", 14), ("Bulgu", 62), ("Kategori", 52), ("Güven skoru", 30), ("Düzey", 24)]
    DUZEY_RENK: ClassVar[dict[str, str]] = {"Yüksek": "#0F8A6A", "Orta": "#B7791F", "Düşük": "#C53040"}

    def __init__(self, rapor: Rapor):
        super().__init__(format="A4")
        self.rapor = rapor
        klasor = Path(__file__).resolve().parent / "fonts"
        self.add_font("Rapor", "", str(klasor / "LiberationSans-Regular.ttf"))
        self.add_font("Rapor", "B", str(klasor / "LiberationSans-Bold.ttf"))
        self.add_font("Emoji", "B", str(klasor / "NotoEmoji-Bold.ttf"))
        self.set_fallback_fonts(["Emoji"], exact_match=False)
        self.set_auto_page_break(False)
        self.set_margins(self.KENAR, self.KENAR, self.KENAR)
        self.genislik = self.w - 2 * self.KENAR
        self.set_title(f"DentaVision AI Raporu - {rapor.hasta_adi.strip() or rapor.rontgen_adi}")
        self.set_lang("tr")

    def footer(self) -> None:
        self.set_y(-10)
        self._yazi(8, "#7FA3BF")
        self.cell(0, 5, f"Sayfa {self.page_no()} / {{nb}}", align="R")

    def _desteklenmeyen(self, metin: str) -> str:
        yazi_tipleri = [self.fonts[ad].cmap for ad in ("raporB", "emojiB")]
        return "".join(sorted({c for c in metin if c not in self.GORUNMEZ
                               and not any(ord(c) in harfler for harfler in yazi_tipleri)}))

    def _yazi(self, boyut: float, renk: str, kalin: bool = False) -> None:
        self.set_font("Rapor", "B" if kalin else "", boyut)
        self.set_text_color(*_hex_rgb(renk))

    def _kutu(self, x: float, y: float, w: float, h: float, dolgu: str, cizgi: str, yaricap: float = 2.5) -> None:
        self.set_fill_color(*_hex_rgb(dolgu))
        self.set_draw_color(*_hex_rgb(cizgi))
        self.rect(x, y, w, h, style="DF", round_corners=True, corner_radius=yaricap)

    def _yer_ac(self, yukseklik: float) -> bool:
        if self.y + yukseklik <= self.ALT_SINIR:
            return False
        self.add_page()
        self.set_y(self.KENAR)
        return True

    def _baslik(self, metin: str, devami: float = 0) -> None:
        self._yer_ac(12 + devami)
        y = self.y + 4
        self.set_fill_color(*_hex_rgb("#36D7F2"))
        self.rect(self.KENAR, y, 1.1, 5.5, style="F")
        self.set_xy(self.KENAR + 3, y)
        self._yazi(12, "#0A2040", True)
        self.cell(0, 5.5, metin)
        self.set_y(y + 8)

    def _ust_bant(self) -> None:
        with self.use_pattern(LinearGradient(0, 0, self.w, 0, colors=["#0A2040", "#0D5690"])):
            self.rect(0, 0, self.w, 34, style="F")
        self.set_xy(self.KENAR, 7)
        self._yazi(8, "#36D7F2", True)
        self.set_char_spacing(1.2)
        self.cell(0, 4, "ÖN DEĞERLENDİRME RAPORU")
        self.set_char_spacing(0)
        self.set_xy(self.KENAR, 13)
        self._yazi(22, "#FFFFFF", True)
        self.cell(self.get_string_width("DentaVision ") + 0.5, 9, "DentaVision ")
        self._yazi(22, "#36D7F2", True)
        self.cell(0, 9, "AI")
        self.set_xy(self.KENAR, 24)
        self._yazi(10, "#D6F3FF")
        self.cell(0, 5, "Yapay zekâ destekli diş röntgeni analiz sistemi")
        self.set_y(39)

    def _bilgiler(self) -> None:
        r = self.rapor
        rontgen_adi = "".join("?" if self._desteklenmeyen(c) else c for c in r.rontgen_adi)
        alanlar = [("HASTA", r.hasta_adi.strip() or "Belirtilmedi"), ("HEKİM", r.kullanici.ad.strip() or "Belirtilmedi"),
                   ("TARİH", r.tarih.strftime("%d.%m.%Y %H:%M")), ("RÖNTGEN", rontgen_adi)]
        alanlar = [(ad, "".join(c for c in deger if c not in self.GORUNMEZ)) for ad, deger in alanlar]
        ara, y = 3.0, self.y
        w = (self.genislik - 3 * ara) / 4
        self._yazi(10, "#0A2040", True)
        satirlar = [self.multi_cell(w - 6, 4.6, d, align="L", dry_run=True, output="LINES")[:6] for _, d in alanlar]
        yukseklik = 11 + 4.6 * max(len(s) for s in satirlar)
        for i, ((ad, _), metin) in enumerate(zip(alanlar, satirlar)):
            x = self.KENAR + i * (w + ara)
            self._kutu(x, y, w, yukseklik, "#F1F7FC", "#DCE8F2")
            self.set_xy(x + 3, y + 2.5)
            self._yazi(7.5, "#4A6580", True)
            self.cell(w - 6, 4, ad)
            self._yazi(10, "#0A2040", True)
            for j, satir in enumerate(metin):
                self.set_xy(x + 3, y + 7.5 + 4.6 * j)
                self.cell(w - 6, 4.6, satir)
        self.set_y(y + yukseklik)

    def _resim(self, kalan_icerik: float) -> None:
        with Image.open(io.BytesIO(self.rapor.isaretli_png)) as kaynak:
            resim = kaynak.convert("RGB")
        resim.thumbnail((2400, 2400))
        tampon = io.BytesIO()
        resim.save(tampon, format="JPEG", quality=92)
        oran = resim.height / resim.width
        bos = self.ALT_SINIR - self.y - 12
        en_fazla = bos - kalan_icerik
        if en_fazla < min(self.MIN_RESIM, self.genislik * oran):
            en_fazla = min(bos, 125.0)
        yukseklik = min(self.genislik * oran, en_fazla)
        genislik = yukseklik / oran
        self._baslik("İşaretli röntgen")
        self.image(tampon, x=(self.w - genislik) / 2, y=self.y, w=genislik, h=yukseklik)
        self.set_y(self.y + yukseklik)

    def _ozet(self) -> None:
        ozet = self.rapor.ozet()
        self._baslik("Özet", 8)
        if not ozet:
            self._yazi(9.5, "#0A2040")
            self.multi_cell(0, 5, "Bulgu tespit edilmedi. Bu sonuç, bulgu olmadığı veya hastanın sağlıklı olduğu "
                                  "anlamına gelmez.", new_x="LMARGIN", new_y="NEXT")
            return
        x, y = self.KENAR, self.y
        for kategori, sayi in ozet.items():
            metin = f"{sayi}  {kategori}"
            self._yazi(9, "#0A2040", True)
            w = self.get_string_width(metin) + 12
            if x + w > self.w - self.KENAR:
                x, y = self.KENAR, y + 9
            self._kutu(x, y, w, 7, "#F1F7FC", "#DCE8F2", 3.4)
            self.set_fill_color(*_hex_rgb(KATEGORILER.get(kategori, {"renk": "#8FA6BF"})["renk"]))
            self.rect(x + 3.5, y + 2.2, 2.6, 2.6, style="F")
            self.set_xy(x + 7, y)
            self.cell(w - 7, 7, metin)
            x += w + 2.5
        self.set_y(y + 7)

    def _tablo_basi(self) -> None:
        self.set_fill_color(*_hex_rgb("#0A2040"))
        self._yazi(9, "#FFFFFF", True)
        self.set_x(self.KENAR)
        for ad, w in self.SUTUNLAR:
            self.cell(w, self.SATIR, f" {ad}", fill=True)
        self.set_y(self.y + self.SATIR)

    def _tablo(self) -> None:
        bulgular = self.rapor.bulgular
        self._baslik(f"Bulgular ({len(bulgular)})", 2 * self.SATIR)
        if not bulgular:
            self._yazi(9.5, "#0A2040")
            self.cell(0, 5, "Listelenecek bulgu yok.")
            self.set_y(self.y + 5)
            return
        self._tablo_basi()
        for i, b in enumerate(bulgular):
            if self._yer_ac(self.SATIR):
                self._tablo_basi()
            y = self.y
            self.set_fill_color(*_hex_rgb("#F1F7FC" if i % 2 else "#FFFFFF"))
            self.set_draw_color(*_hex_rgb("#E3ECF4"))
            self.rect(self.KENAR, y, self.genislik, self.SATIR, style="F")
            self.line(self.KENAR, y + self.SATIR, self.KENAR + self.genislik, y + self.SATIR)
            self.set_x(self.KENAR)
            for (ad, w), deger in zip(self.SUTUNLAR, [str(b.no), b.ad, b.kategori, b.yuzde, b.guvenDuzeyi]):
                self._yazi(9.5, self.DUZEY_RENK[b.guvenDuzeyi] if ad == "Düzey" else "#0A2040", ad in ("Bulgu", "Düzey"))
                if ad == "Bulgu":
                    self.set_fill_color(*_hex_rgb(b.renk))
                    self.rect(self.x + 1.2, y + 2.5, 2.6, 2.6, style="F")
                    self.set_x(self.x + 4.5)
                    w -= 4.5
                self.cell(w, self.SATIR, f" {deger}")
            self.set_y(y + self.SATIR)

    def _metin_kutusu(self, metin: str, yazi: str, dolgu: str, cizgi: str) -> None:
        self._yazi(8.5, yazi)
        satirlar = self.multi_cell(self.genislik - 8, 4.4, metin, align="L", dry_run=True, output="LINES")
        yukseklik = 4.4 * len(satirlar) + 5
        self._yer_ac(yukseklik + 4)
        y = self.y + 4
        self._kutu(self.KENAR, y, self.genislik, yukseklik, dolgu, cizgi)
        self.set_xy(self.KENAR + 4, y + 2.5)
        self.multi_cell(self.genislik - 8, 4.4, metin, align="L")
        self.set_y(y + yukseklik)

    def _imza(self) -> None:
        self._yer_ac(20)
        y = self.y + 14
        self.set_draw_color(*_hex_rgb("#AAC5D7"))
        self._yazi(9, "#33506B", True)
        w = self.genislik * 0.4
        for x, metin in ((self.KENAR, "Hekim değerlendirmesi"), (self.w - self.KENAR - w, "İmza")):
            self.line(x, y, x + w, y)
            self.set_xy(x, y + 1)
            self.cell(w, 5, metin)

    def uret(self) -> bytes:
        r = self.rapor
        if self._desteklenmeyen(r.hasta_adi.strip() + r.kullanici.ad.strip()):
            raise DentaVisionHatasi(
                HataTuru.PDF_OLUSTURULAMADI,
                "Hasta veya hekim adındaki bazı karakterler PDF'de gösterilemiyor. Adı Latin harfleriyle yazın "
                "veya 'Raporu indir' ile HTML raporunu kullanın.")
        dusuk = sum(1 for b in r.bulgular if b.guvenDuzeyi == "Düşük")
        self.add_page()
        self._ust_bant()
        self._bilgiler()
        self._resim(80 + (len(r.bulgular) + 1) * self.SATIR + (14 if dusuk else 0) + (9 if len(r.ozet()) > 3 else 0))
        self._ozet()
        self._tablo()
        if dusuk:
            self._metin_kutusu(f"{dusuk} bulgu düşük güvenle tespit edildi; bu bulgular kesin değildir ve hekim "
                               "tarafından dikkatle değerlendirilmelidir.", "#7A4A00", "#FFF4E5", "#FFB45B")
        self._metin_kutusu(
            f"Model: {r.model_bilgisi} · Güven eşiği: {f'{r.guven_esigi:.2f}'.replace('.', ',')}\n"
            "Bu rapor yapay zekâ tarafından üretilmiş bir ön değerlendirmedir; kesin tanı içermez. Güven skoru modelin "
            "kendi tahminine verdiği puandır; hastalık olasılığı değildir. Tespit edilmeyen bulgular mevcut olabilir. "
            "Nihai klinik değerlendirme hekime aittir. Akademik prototip; klinik kullanım için bağımsız doğrulama "
            "gerekir.", "#33506B", "#F1F7FC", "#DCE8F2")
        self._imza()
        return bytes(self.output())
