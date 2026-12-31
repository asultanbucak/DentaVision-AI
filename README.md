# DentaVision AI

## Proje Hakkında

DentaVision AI, panoramik diş röntgenlerindeki olası bulguları tespit eden bir web uygulamasıdır. Kullanıcı bir röntgen yükler; YOLOv8s modeli bulguları bulur, röntgen üzerinde işaretler ve sonuçlar bir ön değerlendirme raporu olarak indirilir.

> Akademik prototiptir. Klinik teşhis yerine geçmez; nihai değerlendirme hekime aittir.

---

## Projenin Amacı

Projenin amacı, nesne tespiti yöntemiyle diş röntgenlerinin ön analizini yapan, çalışan ve anlaşılır bir sistem geliştirmektir.

Proje kapsamında;

- Röntgendeki bulguların otomatik olarak tespit edilmesi,
- Bulguların röntgen üzerinde işaretlenmesi,
- Her bulgu için model güven skorunun gösterilmesi,
- Hatalı ve düşük kaliteli dosyaların kontrol edilmesi,
- Sonuçların rapor olarak indirilebilmesi

hedeflenmiştir.

---

## Kullanılan Teknolojiler

| Teknoloji           | Kullanım Amacı                                      |
| ------------------- | --------------------------------------------------- |
| Python              | Temel programlama dili                              |
| YOLOv8s             | Nesne tespit modeli                                 |
| Ultralytics 8.4.239 | Modelin eğitilmesi, test edilmesi ve çalıştırılması |
| OpenCV              | Görüntü netlik kontrolü                             |
| NumPy               | Sayısal işlemler                                    |
| Pillow (PIL)        | Görüntü okuma ve bulguları işaretleme               |
| Streamlit           | Web arayüzü                                         |
| Google Colab        | Model eğitimi (T4 GPU)                              |

---

## Veri Seti ve Model Eğitimi

### Veri Seti

Projede Mendeley Data üzerinde yayımlanan **DentalOPG-1550** veri setinin 3. sürümü kullanılmıştır.

```
train/          # 1.068 röntgen
├── images
└── labels

valid/          # 303 röntgen
├── images
└── labels

test/           # 154 röntgen
├── images
└── labels
```

Veri setindeki 14 sınıf ve etiket sayıları:

| Sınıf                  | Türkçe karşılığı        | Eğitim | Doğrulama | Test  |
| ---------------------- | ----------------------- | ------ | --------- | ----- |
| Normal Teeth           | Normal diş              | 5.112  | 1.491     | 677   |
| Caries                 | Çürük                   | 1.101  | 312       | 165   |
| Missing Teeth          | Eksik diş               | 1.087  | 301       | 159   |
| Rootcanel              | Kanal tedavisi          | 617    | 186       | 91    |
| BDR                    | Kök kalıntısı           | 563    | 149       | 98    |
| Filling                | Dolgu                   | 541    | 142       | 55    |
| Cap                    | Kaplama (kuron)         | 403    | 169       | 64    |
| Horizontal Impaction   | Yatay gömülü diş        | 214    | 41        | 22    |
| Unerupted Wisdom Teeth | Sürmemiş 20'lik diş     | 213    | 49        | 54    |
| Distoangular impaction | Distoangüler gömülü diş | 77     | 28        | 13    |
| apical abscss          | Kök ucu lezyonu (apse)  | 72     | 16        | 10    |
| Mixed Dentition        | Karma dişlenme          | 67     | 21        | 7     |
| Periodontities         | Periodontitis           | 38     | 13        | 3     |
| Bridge                 | Köprü                   | 36     | 16        | 4     |
| **Toplam**             |                         | 10.141 | 2.934     | 1.422 |

### Eğitim Süreci

Model Google Colab ortamında T4 GPU ile eğitilmiştir.

| Ayar           | Değer   |
| -------------- | ------- |
| Model          | YOLOv8s |
| Epoch          | 50      |
| Batch size     | 16      |
| Görüntü boyutu | 640×640 |
| Patience       | 15      |

Model önce 15 epoch ile eğitilmiştir:

![15 epoch eğitim çıktısı](images/egitim_15_epoch.png)

Ardından eğitim 50 epoch ile yeniden yapılmıştır:

![50 epoch eğitim çıktısı](images/egitim_50_epoch.png)

İki eğitimin en iyi epoch değerleri, aynı 303 röntgenlik **doğrulama kümesi** üzerinde karşılaştırılmıştır:

| Eğitim   | En iyi epoch | Precision | Recall | mAP50 | mAP50-95 |
| -------- | ------------ | --------- | ------ | ----- | -------- |
| 15 epoch | 14           | 0,595     | 0,558  | 0,556 | 0,250    |
| 50 epoch | 49           | 0,645     | 0,627  | 0,603 | 0,270    |

50 epoch dört ölçütte de daha iyi sonuç vermiştir. En iyi model 49. epoch'ta elde edilmiş ve `best.pt` olarak kaydedilmiştir.

![Eğitim grafikleri](images/egitim_grafikleri.png)

Grafiklerde doğrulama başarısının son epoch'larda yavaş arttığı görülmektedir. Eğitim kaybı düşmeye devam ederken doğrulama kaybı yaklaşık 20. epoch'tan sonra düşmemiştir. Bu, aşırı öğrenmenin başlamış olabileceğini gösterir.

---

## Sistem Mimarisi

Sistem aşağıdaki çalışma mantığına sahiptir:

1. Kullanıcı bir röntgen yükler veya örnek röntgenlerden birini seçer.
2. Dosyanın uzantısı, boyutu, gerçek formatı ve çözünürlüğü kontrol edilir.
3. Görüntünün çözünürlüğü, netliği, gri tonlu olup olmadığı ve panoramik röntgene benzeyip benzemediği değerlendirilir.
4. Görüntü YOLOv8s modeline gönderilir.
5. Güven skoru 0,30 ve üzerinde olan tahminler alınır.
6. Çakışan kutular NMS ile elenir.
7. Bulgular güven skoruna göre sıralanır ve röntgen üzerinde işaretlenir.
8. Sonuçlar ekranda gösterilir ve rapor oluşturulur.

<img src="images/sistem_akisi.png" alt="Sistem akış diyagramı" width="420">

**Güven eşiği:** Skoru 0,30'un altında kalan tahminler gösterilmez. Eşik düşürülürse daha çok bulgu yakalanır ama yanlış tahminler de artar.

**NMS (Non-Maximum Suppression):** Model aynı bölge için birden fazla kutu üretebilir. IoU değeri 0,50'nin üzerinde çakışan kutulardan yalnızca skoru en yüksek olan bırakılır. Uygulamada bu işlem sınıf ayrımı yapılmadan uygulanır.

**Gösterilen sınıflar:** Model 14 sınıfla eğitilmiştir. Normal Teeth sınıfı bir bulgu olmadığı için arayüzde filtrelenir ve 13 sınıf gösterilir.

### Nesne Yönelimli Yapı

| Sınıf            | Görevi                                                                |
| ---------------- | --------------------------------------------------------------------- |
| `Rontgen`        | Dosyayı açar, format ve kalite kontrollerini yapar                    |
| `AnalizServisi`  | Modeli yükler, çalıştırır ve sonuçları `Bulgu` nesnelerine çevirir    |
| `Bulgu`          | Bir tespitin türünü, konumunu ve güven skorunu tutar, görüntüye çizer |
| `Rapor`          | Bulgulardan HTML raporu üretir                                        |
| `Kullanici`      | Hekim adını ve rolünü tutar, rolün işlem yetkisini kontrol eder       |
| `HataYoneticisi` | Hataları yakalar ve kaydeder                                          |

![UML sınıf diyagramı](images/uml_sinif_diyagrami.png)

`Kullanici` sınıfı gerçek bir giriş sistemi değildir. Uygulamada şifre veya kimlik doğrulama yoktur; sınıf yalnızca rol ve yetki mantığını göstermek için kullanılır. Uygulama "Diş hekimi" rolüyle açılır.

---

## Kullanıcı Arayüzü

Arayüz üç sayfadan oluşur: Röntgen Yükle, Analiz Et ve Rapor Oluştur. Sistemin başlangıç ekranı aşağıda gösterilmektedir.

![Başlangıç ekranı](images/anasayfa.png)

Yeni bir röntgen yüklendiğinde veya görüntü kaynağı değiştirildiğinde önceki analiz sonucu ve hasta adı temizlenir.

---

## Analiz Sonrası Bulgu Paneli

Röntgen analizi tamamlandıktan sonra sistem aşağıdaki bilgileri kullanıcıya sunmaktadır:

- Kategorilere göre bulgu sayısı
- Toplam bulgu sayısı
- Her bulgunun adı ve güven skoru
- Bulguların işaretlendiği röntgen
- Orijinal röntgen

![Bulgu paneli](images/analiz_paneli.png)

Hasta ve hekim adı girilerek rapor oluşturulabilir. Rapor **HTML dosyası** olarak indirilir. PDF isteyen kullanıcı, dosyayı tarayıcıda açıp Yazdır menüsünden PDF olarak kaydedebilir.

![Rapor ekranı](images/rapor.png)

Raporun sonunda bulgu tablosu ve uyarı metni yer alır.

![Rapordaki bulgu tablosu](images/rapor_bulgular.png)

---

## Test Sonuçları

### Kullanılan Ölçütler

| Ölçüt     | Anlamı                                                                                                              |
| --------- | ------------------------------------------------------------------------------------------------------------------- |
| IoU       | Tahmin edilen kutu ile gerçek kutunun ne kadar örtüştüğü (0 ile 1 arası)                                            |
| Precision | Modelin işaretlediği bulguların ne kadarının doğru olduğu                                                           |
| Recall    | Gerçekte var olan bulguların ne kadarının bulunduğu                                                                 |
| mAP50     | IoU en az 0,50 kabul edildiğinde sınıfların ortalama başarısı                                                       |
| mAP50-95  | IoU eşiği 0,50'den 0,95'e çıkarılırken elde edilen ortalama başarı; kutuların tam yerine oturmasını daha sıkı ölçer |

### Test Kümesi Sonuçları

Model, eğitimde ve model seçiminde kullanılmayan 154 röntgenlik **test kümesi** ile değerlendirilmiştir. Bu değerler yukarıdaki doğrulama sonuçlarından ayrıdır.

| Precision | Recall | mAP50 | mAP50-95 |
| --------- | ------ | ----- | -------- |
| 0,576     | 0,595  | 0,557 | 0,246    |

![Sınıf bazlı test çıktısı](images/test_metrikleri.png)

### Örnek Test Sonuçları

Aşağıdaki üç röntgen test kümesinden seçilmiştir.

#### Test Sonucu 1

![Test sonucu 1](images/test_sonucu_1.png)

Model 6 bulgu işaretlemiştir.

#### Test Sonucu 2

![Test sonucu 2](images/test_sonucu_2.png)

Model 4 bulgu işaretlemiştir.

#### Test Sonucu 3

![Test sonucu 3](images/test_sonucu_3.png)

Model 1 bulgu ile işaretlenmiştir.

---

## Güven Düzeyi Belirleme Yöntemi

Model her tahmin için 0 ile 1 arasında bir güven skoru üretir. Arayüzde ve raporda bu skor yüzde olarak gösterilir:

Güven Skoru (%) = Skor × 100

Örneğin skoru 0,788 olan bir bulgu %78,8 olarak gösterilir.

| Güven Skoru       | Düzey  |
| ----------------- | ------ |
| %30 ile %40 arası | Düşük  |
| %40 ile %60 arası | Orta   |
| %60 ve üzeri      | Yüksek |

Bu skor modelin kendi tahminine verdiği puandır. Hastalık olasılığı veya klinik doğruluk oranı değildir.

---

## Hata Yönetimi

| Durum                                        | Sistem davranışı                                             |
| -------------------------------------------- | ------------------------------------------------------------ |
| Desteklenmeyen uzantı                        | Yalnızca JPG, PNG ve BMP kabul edilir                        |
| Uzantısı değiştirilmiş dosya                 | Dosyanın gerçek formatı okunur, uygun değilse reddedilir     |
| Bozuk veya yarım dosya                       | Hata mesajı gösterilir, analiz başlatılmaz                   |
| 25 MB'tan büyük dosya                        | Reddedilir                                                   |
| 40 megapikselden büyük görüntü               | Belleği zorlamaması için açılmadan reddedilir                |
| Düşük çözünürlük, bulanıklık, renkli görüntü | Uyarı verilir, kullanıcı isterse devam eder                  |
| Panoramik röntgene benzemeyen görüntü        | Uyarı verilir, kullanıcı isterse devam eder                  |
| `best.pt` eksik, bozuk veya farklı bir model | Açıklayıcı hata mesajı gösterilir                            |
| Bulgu tespit edilmemesi                      | Bunun hastanın sağlıklı olduğu anlamına gelmediği belirtilir |

Benzerlik kontrolü, `best.pt` modelinin görüntüden çıkardığı özellikleri küçük bir sınıflandırıcıyla (`rontgen_kontrol.npz`) değerlendirir. Otomatik bir tahmindir; dosyanın gerçekten bir diş röntgeni olduğunu garanti etmez ve seyrek de olsa gerçek bir röntgende uyarı verebilir. `best.pt` yeniden eğitilirse kontrol devre dışı kalır; yeniden etkinleştirmek için `python rontgen_kontrol.py --diger <röntgen olmayan fotoğrafların klasörü>` çalıştırılmalıdır.

---

## Kurulum

Bilgisayarda Python 3.10 veya üzeri kurulu olmalıdır.

Gerekli kütüphaneler proje klasöründe aşağıdaki komutla kurulur:

```bash
pip install -r requirements.txt
```

macOS'ta `pip` yerine `python3 -m pip` kullanılabilir.

---

## Çalıştırma

### Yöntem 1

Windows kullanıcıları doğrudan:

```
calistir.bat
```

dosyasına çift tıklayarak projeyi çalıştırabilirler. İlk açılışta gerekli kütüphaneler otomatik kurulur.

### Yöntem 2

Terminal üzerinden (Windows ve macOS):

```bash
streamlit run app.py
```

macOS'ta komut bulunamazsa:

```bash
python3 -m streamlit run app.py
```

Uygulama açıldıktan sonra **Örnek röntgen** seçeneğiyle hazır röntgenlerden biri denenebilir.

---

## Proje Dizini

```
DentaVision-AI/
│
├── .streamlit/config.toml   # Arayüz teması
├── images/                  # README görselleri
├── train/                   # Eğitim verisi
├── valid/                   # Doğrulama verisi
├── test/                    # Test verisi
├── ornekler/                # 8 örnek röntgen (test kümesinden)
├── app.py                   # Streamlit arayüzü
├── siniflar.py              # Projenin sınıfları
├── egitim.py                # Eğitim ve test kodu
├── rontgen_kontrol.py       # Röntgene benzerlik kontrolünün eğitimi
├── rontgen_kontrol.npz      # Eğitilmiş benzerlik kontrolü
├── best.pt                  # Eğitilmiş model
├── data.yaml                # Veri seti yolları ve sınıf adları
├── logo.svg
├── calistir.bat
├── requirements.txt
└── README.md
```

---

## Projenin Katkıları

Bu proje sayesinde;

- Diş röntgenlerinin ön analizini yapan bir uygulama geliştirilmiştir.
- YOLOv8s modeli 14 sınıflı bir diş röntgeni veri setiyle eğitilmiş ve test edilmiştir.
- Modelin başarısı 154 röntgenlik test kümesiyle ölçülmüştür.
- Bulgular güven skorlarıyla gösterilip raporlanabilir hale getirilmiştir.

---

## Geliştiriciler

- Ayşe Buçak
- Havva Yıldız
- Ruha Amino
- Malak Hammamy
