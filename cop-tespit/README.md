# Çöp tespiti (T3 Gemstone O1)

IMX219 kamera görüntüsünde beş çöp sınıfını bulan ve robot kola hedefin merkez noktasını veren nesne tespiti.
Sınıflar: teneke, pet şişe, kağıt, karton kutu, ambalaj. T3 Gemstone Challenge (Uçta Yapay Zekâ) için hazırlandı.

**Durum (20 Aralık 2026):** Model eğitildi ve C7x hızlandırıcısı için derlendi. Derlenmiş model bilgisayarda TIDL
emülasyonuyla sınandı. **Kartın kendisinde henüz çalıştırılmadı:** kart üzerindeki FPS ve IMX219 ile canlı çalışma ölçülmedi.

## Yapılanlar

1. **Model seçimi:** TI'ın AM67A için yayımladığı, COCO ile eğitilmiş YOLOX-nano-lite (416×416). Katmanlarının tamamı TIDL ile hızlandırıcıda çalışıyor.
2. **Veri:** TACO, CLICK ve GreenSnap'ten seçilen gerçek fotoğraflar beş sınıfa eşlendi. Test görsellerine çok benzeyen eğitim görselleri algısal özetle (dhash) atıldı.
3. **Eğitim:** RTX 4050 Laptop (6 GB) üzerinde 150 epoch, yaklaşık 2 saat. Sıcaklık korumalı betikle yürütüldü, GPU en fazla 75 °C oldu.
4. **Dışa aktarma:** PyTorch modeli TI'ın ONNX grafik yapısına çevrildi (kutu çözme ve NMS dahil).
5. **Derleme:** edgeai-tidl-tools 11_00_06_00, 8 bit niceleme; ilk evrişim ile 9 tespit başı evrişiminin çıkışı 16 bit. Kalibrasyon 12 görsel, 12 yineleme. 219 düğümün 219'u C7x'te.
6. **Kart uygulaması:** canlı kamera, video ve test seti değerlendirmesi. CPU işleri 0. ve 1. çekirdeğe sabit.

## Veri

| Bölme | Görsel | Etiket | Kaynak |
|---|---|---|---|
| eğitim | 5059 | 6355 | TACO 1256, CLICK 923, GreenSnap 2880 |
| doğrulama | 866 | 1010 | üç kaynaktan |
| test (`veri/hazir/test-seti`) | 240 | 310 | TACO ve CLICK |
| yakın çekim testi | 787 | 827 | GreenSnap |

Eğitim görselleri boyutları nedeniyle depoda yok; `egitim/01_indir.py` ve `02_veri_hazirla.py` ile yeniden oluşturulur.

## Sonuçlar

| Test | Çalışma biçimi | mAP@0.5 | mAP@0.5:0.95 |
|---|---|---|---|
| Doğrulama, epoch 150 | PyTorch | 0,704 | 0,546 |
| Test, 240 görsel (açık hava) | ONNX, kayan nokta | 0,377 | 0,249 |
| Test, 240 görsel (açık hava) | derlenmiş model, C7x emülasyonu | 0,388 | 0,261 |
| Yakın çekim, 787 görsel (ambalaj yok) | PyTorch | 0,943 | 0,738 |

Derlenmiş modelin 240 görseldeki sınıf başına AP50 değerleri: teneke 0,47, pet şişe 0,58, kağıt 0,35, karton kutu 0,12, ambalaj 0,42.
0,3 eşiğinde kesinlik 0,50, duyarlılık 0,41.

**Bilinen sınırlar**
- Test nesnelerinin %44'ü model girişinde 32 pikselden küçük ve model bunların çoğunu kaçırıyor. Kamera nesneye yakın olmalı.
- Açık hava testinde en zayıf sınıf karton kutu.
- `sonuclar/` içindeki süreler bilgisayara aittir; `test_c7x.json` emülatör hızıdır, kartın hızı değildir.

## Kartta çalıştırma

Gerekenler: T3 Gemstone OS Minimal v2026.1, `t3-gem-o1-edgeai` 11.0, `/boot/uEnv.txt` içinde
`k3-am67a-t3-gem-o1-edgeai-apps.dtbo` ve `k3-am67a-t3-gem-o1-csi0-imx219.dtbo`.

```bash
git clone https://github.com/Mustafaisa027/cop-arabasi.git
cd cop-arabasi/cop-tespit/kart
sudo su                              # root gerekir
source /opt/t3-edgeai-env            # sudo su'dan sonra

./degerlendir.sh                     # test seti: doğruluk ve gerçek FPS -> sonuc.json

/usr/local/bin/gem-camera-setup      # canlı kamera
taskset -c 0,1 python3 src/kamera.py --model model --kaynak imx219 --kaydet cikti.mp4
```

`kamera.py` her kare için bir JSON satırı yazar: sınıf, skor, kutu ve merkez. Robot kol merkez noktasını hedef alır;
üst klasördeki servo kodlarıyla bağlantısı henüz yapılmadı.

## Dosyalar

| Yol | İçerik |
|---|---|
| `kart/` | kartta çalışan kod (`model` ve `test-seti` aşağıdaki klasörlere bağlantıdır) ve yarışma README şablonu |
| `model/son/` | `agirlik.pth` (epoch 150), `model.onnx`, `model.prototxt`, `siniflar.txt`, `artifacts/` (C7x çıktısı) |
| `egitim/` | sırayla: ortam, indirme, veri hazırlama, eğitim, dışa aktarma, derleme, paketleme, test |
| `veri/hazir/test-seti/` | 240 test görseli ve YOLO etiketleri |
| `veri/hazir/*.json` | eğitim, doğrulama ve test bölmeleri ile etiketleri (COCO biçimi) |
| `CALISMA_GUNLUGU.md` | kararlar, sorunlar, kontroller ve kalan işler |
| `kayit/egitim/` | eğitim kaydı ve GPU sıcaklık/güç kaydı |
| `sonuclar/` | test sonuçları ve derleme kayıtları |
| `izle.sh` | eğitimi canlı izleme |

Eğitim betikleri ayrıca `ortam/`, `araclar/` ve `model/coco/` klasörlerini bekler. Bunlar TI'ın edgeai-mmdetection,
edgeai-tidl-tools ve edgeai-modelzoo yayınlarından indirilir; boyutları nedeniyle depoda yok.

## Kaynaklar ve lisanslar

- YOLOX-nano-lite ve edgeai-mmdetection, Texas Instruments: BSD-3-Clause (temeli MMDetection: Apache-2.0)
- [TACO](http://tacodataset.org): CC BY 4.0. Görseller küçültüldü, etiketler beş sınıfa eşlendi.
- [CLICK](https://huggingface.co/datasets/manjt/click_trash_dataset): MIT
- [GreenSnap](https://huggingface.co/datasets/AhmedKhaled391/GreenSnap-7class-waste): kaynağa göre CC BY 4.0, CC0, MIT

Kod ve betikler Claude Code yardımıyla hazırlandı.
