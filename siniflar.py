from __future__ import annotations

import base64
import copy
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
    BENZERLIK_ESIGI: ClassVar[float] = 0.25
    BENZEMIYOR_MESAJI: ClassVar[str] = ("Bu görüntü panoramik diş röntgenine benzemiyor. Doğru dosyayı yüklediğinizden "
                                        "emin olun; analiz sonuçları anlamsız olabilir.")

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

    @classmethod
    def benzemiyor(cls, benzerlik: Optional[float]) -> bool:
        return benzerlik is not None and benzerlik < cls.BENZERLIK_ESIGI

    def dogrula(self, hataYoneticisi: Optional[HataYoneticisi] = None,
                benzerlik: Optional[float] = None) -> list[dict]:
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
        if self.benzemiyor(benzerlik):
            hy.bildir(HataTuru.DUSUK_KALITE, self.BENZEMIYOR_MESAJI)
            k.append({"kontrol": "Röntgen görünümü", "durum": "uyari", "detay": "Panoramik röntgene benzemiyor"})
        elif renk_farki > self.RENK_ESIGI:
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
    KONTROL_DOSYASI: ClassVar[str] = "rontgen_kontrol.npz"

    def __init__(self, model_yolu: str):
        self.model_yolu = model_yolu
        self.model = None
        self._kontrol_agi = None
        self._kontrol: Optional[tuple[np.ndarray, float]] = None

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
        # Analizle aynı anda çalışabilmesi için kontrol, modelin ayrı bir kopyasını kullanır.
        self._kontrol_agi = copy.deepcopy(model.model).float().eval()
        self._kontrol = self._kontrolYukle()
        return self

    def modelOzeti(self) -> str:
        return hashlib.sha1(Path(self.model_yolu).read_bytes()).hexdigest()

    def _kontrolYukle(self) -> Optional[tuple[np.ndarray, float]]:
        yol = Path(self.model_yolu).with_name(self.KONTROL_DOSYASI)
        if not yol.exists():
            return None
        with np.load(yol) as d:
            # Ağırlıklar yalnızca birlikte eğitildikleri best.pt ile geçerlidir.
            return (d["agirlik"], float(d["sabit"])) if str(d["model"]) == self.modelOzeti() else None

    def ozellikCikar(self, goruntu: Image.Image) -> np.ndarray:
        import torch
        gri = np.array(goruntu.convert("L"))
        dolu = gri > 12
        satir, sutun = np.where(dolu.mean(1) > 0.1)[0], np.where(dolu.mean(0) > 0.1)[0]
        if len(satir) > 20 and len(sutun) > 20:  # röntgenin çevresindeki siyah kenarları at
            gri = gri[satir[0]:satir[-1] + 1, sutun[0]:sutun[-1] + 1]
        gri = cv2.resize(gri, (640, 640), interpolation=cv2.INTER_AREA)
        girdi = torch.from_numpy(gri).float().div(255).expand(1, 3, 640, 640)
        with torch.no_grad():
            return self._kontrol_agi.predict(girdi, embed=[len(self._kontrol_agi.model) - 2])[0].numpy()

    def rontgenBenzerligi(self, rontgen: Rontgen) -> Optional[float]:
        """Görüntünün panoramik röntgene benzerliği (0-1); kontrol kullanılamıyorsa None."""
        if self.model is None:
            self.modeliYukle()
        if self._kontrol is None:
            return None
        if rontgen.goruntu is None:
            rontgen.yukle()
        agirlik, sabit = self._kontrol
        return float(1 / (1 + np.exp(-(self.ozellikCikar(rontgen.goruntu) @ agirlik + sabit))))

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

    def dosyaAdi(self) -> str:
        cevir = str.maketrans("çÇğĞıİöÖşŞüÜâÂ", "cCgGiIoOsSuUaA")
        ad = (self.hasta_adi.strip() or "Hasta").translate(cevir)
        ad = "_".join("".join(c if c.isalnum() else " " for c in ad).split()) or "Hasta"
        return f"DentaVision_Rapor_{ad}_{self.tarih:%d-%m-%Y}.html"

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
