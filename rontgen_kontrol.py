"""Yüklenen görüntünün panoramik röntgene benzeyip benzemediğini kontrol eden küçük sınıflandırıcıyı eğitir.

best.pt yeniden eğitilirse bu dosya da yeniden çalıştırılmalıdır:
    python rontgen_kontrol.py --diger <röntgen olmayan fotoğrafların klasörü, örneğin COCO128>
"""
import argparse
import random
from pathlib import Path

import numpy as np
import torch
from PIL import Image, ImageDraw, ImageFont

from siniflar import AnalizServisi

KLASOR = Path(__file__).resolve().parent
UZANTILAR = {".jpg", ".jpeg", ".png", ".bmp"}


def goruntuler(klasor, adim=1):
    return [Image.open(p) for p in sorted(p for p in Path(klasor).rglob("*") if p.suffix.lower() in UZANTILAR)[::adim]]


def metin_sayfalari(adet=40):
    rnd = random.Random(0)
    for _ in range(adet):
        en, boy = rnd.choice([(800, 1000), (1000, 1000), (1240, 1754), (1400, 800)])
        sayfa, punto = Image.new("L", (en, boy), 255), rnd.randint(14, 40)
        cizim, font, y = ImageDraw.Draw(sayfa), ImageFont.load_default(punto), rnd.randint(20, 150)
        while y < boy * 0.9:
            satir = "".join(rnd.choice("abcdefgh ijklmno 0123") for _ in range(rnd.randint(10, int(en / punto * 1.8))))
            cizim.text((rnd.randint(20, 90), y), satir, fill=0, font=font)
            y += int(punto * rnd.uniform(1.2, 2.5))
        yield sayfa


def egit(rontgenler, digerleri):
    torch.manual_seed(0)
    x = torch.tensor(np.vstack([rontgenler, digerleri])).float()
    y = torch.cat([torch.ones(len(rontgenler)), torch.zeros(len(digerleri))])
    ort, sapma = x.mean(0), x.std(0) + 1e-3
    w, b = torch.zeros(x.shape[1], requires_grad=True), torch.zeros(1, requires_grad=True)
    iyilestirici = torch.optim.Adam([w, b], 0.01)
    for _ in range(500):
        iyilestirici.zero_grad()
        skor = ((x - ort) / sapma) @ w + b
        kayip = torch.nn.functional.binary_cross_entropy_with_logits(skor, y) + 0.01 * (w ** 2).sum()
        kayip.backward()
        iyilestirici.step()
    agirlik = (w / sapma).detach()
    return agirlik.numpy(), float((b - (agirlik * ort).sum()).detach())


if __name__ == "__main__":
    secenekler = argparse.ArgumentParser(description="Röntgen görünümü kontrolünü eğitir")
    secenekler.add_argument("--diger", required=True, help="röntgen olmayan fotoğrafların klasörü")
    secim = secenekler.parse_args()

    servis = AnalizServisi(str(KLASOR / "best.pt")).modeliYukle()
    rontgenler = [servis.ozellikCikar(g) for g in goruntuler(KLASOR / "train" / "images", adim=4)]
    digerleri = [servis.ozellikCikar(g) for g in [*goruntuler(secim.diger), *metin_sayfalari()]]
    agirlik, sabit = egit(np.array(rontgenler), np.array(digerleri))
    np.savez(KLASOR / "rontgen_kontrol.npz", agirlik=agirlik, sabit=sabit, model=servis.modelOzeti())
    print(f"rontgen_kontrol.npz kaydedildi ({len(rontgenler)} röntgen, {len(digerleri)} diğer görüntü).")
