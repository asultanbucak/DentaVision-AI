import argparse
from pathlib import Path

import torch
from ultralytics import YOLO

KLASOR = Path(__file__).resolve().parent
VERI = KLASOR / "data.yaml"

BASLANGIC_MODELI = "yolov8s.pt"
GORUNTU_BOYUTU, BATCH, SABIR = 640, 16, 15


def egit(epoch):
    model = YOLO(BASLANGIC_MODELI)
    model.train(data=str(VERI), epochs=epoch, imgsz=GORUNTU_BOYUTU, batch=BATCH, patience=SABIR,
                project=str(KLASOR / "runs"), name=f"dentavision_{epoch}ep")
    return Path(model.trainer.save_dir) / "weights" / "best.pt"


def test_et(model_yolu):
    sonuc = YOLO(str(model_yolu)).val(data=str(VERI), split="test", project=str(KLASOR / "runs"), name="test")
    print(f"TEST  Precision: {sonuc.box.mp:.3f} | Recall: {sonuc.box.mr:.3f} | "
          f"mAP50: {sonuc.box.map50:.3f} | mAP50-95: {sonuc.box.map:.3f}")


if __name__ == "__main__":
    secenekler = argparse.ArgumentParser(description="DentaVision AI model eğitimi ve testi")
    secenekler.add_argument("--epoch", type=int, default=50, help="eğitim epoch sayısı")
    secenekler.add_argument("--sadece-test", action="store_true", help="eğitim yapmadan mevcut best.pt modelini test eder")
    secim = secenekler.parse_args()

    if secim.sadece_test:
        test_et(KLASOR / "best.pt")
    else:
        if not torch.cuda.is_available():
            print("Uyarı: GPU bulunamadı, eğitim çok uzun sürebilir. Google Colab'da T4 GPU önerilir.")
        yeni_model = egit(secim.epoch)
        test_et(yeni_model)
        print("Yeni model:", yeni_model)
