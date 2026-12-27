# Sade Tarama (Linux)

Kağıt üzerine konan bir objenin fotoğrafından ölçekli 2B çizim çıkaran masaüstü programı. [Android sürümünün](https://github.com/acosgun1/Android-Tarama) Linux karşılığı. Python, Qt (PySide6) ve OpenCV ile yazıldı.

## Kurulum

1. **Releases → son-surum** altından `SadeTarama-linux-x86_64.tar.gz` dosyasını indir.
2. Arşivi aç ve kur:
   ```bash
   tar xzf SadeTarama-linux-x86_64.tar.gz
   cd SadeTarama-linux && ./install.sh
   ```
3. Program uygulama menüsünde **Sade Tarama** adıyla görünür. Terminalden `sade-tarama foto.jpg` komutuyla da açabilirsin.

Kaldırmak için aynı klasördeki `./uninstall.sh` dosyasını çalıştır. Kurulum root yetkisi istemez, her şey `~/.local` altına kurulur.

Kaynak koddan çalıştırmak istersen: `./run.sh`. İlk çalıştırmada `.venv` kurulur.

## Kullanım

| Adım | Ne yapılır |
|---|---|
| **1 Kağıt** | Halkaları kağıdın 4 köşesine sürükle, kağıt ölçüsünü seç ve **Düzelt**'e bas. Perspektif düzeltilir, ölçek kağıttan gelir. |
| **2 Obje** | Halkaları objenin köşelerine sürükle. Kesikli beyaz çizgi uydurulan dikdörtgeni, alt satır ise ölçüsünü, açısını ve köşe sapmasını gösterir. **Hizala** objeyi ekrana paralel oturtur ve kenar payıyla kırpar. Ölçek bu adımda değişmez. **Atla** ile adım geçilebilir. |
| **3 Ölçüm** | **Ölçek** (kumpas referansı), **Delik** (kenarda 3 nokta), **Mesafe** (iki deliğin merkezleri arası), **Çizgi**, **Nokta**. Objenin gerçek eni ve boyu girilirse bunlar da ölçek referansı olur. |
| **Kaydet** | Seçtiğin yere `.png` (DPI bilgisi gömülü), `.dxf`, `.svg` ve `.txt` (özet) kaydedilir. |

DXF birimi mm'dir. Obje hizalandıysa orijin **objenin sol-alt köşesidir**, hizalanmadıysa resmin sol-alt köşesidir.
DXF katmanları: `DELIK`, `DELIK_MERKEZ`, `MESAFE`, `CIZGI`, `NOKTA`, `REFERANS`, `PARCA`, `CERCEVE`.

### Fare ve klavye

| | |
|---|---|
| Tekerlek | Yakınlaştır / uzaklaştır (imlecin olduğu yere doğru) |
| Sol sürükleme (boş alanda), orta ya da sağ tuş | Kaydır |
| Sol sürükleme (halkada) | Noktayı taşı, sürüklerken büyüteç açılır |
| Ok tuşları / Shift + ok | Seçili noktayı 0,25 px / 2 px kaydır |
| Tab | Sonraki noktayı seç |
| `S` `D` `M` `C` `N` | Ölçek, Delik, Mesafe, Çizgi, Nokta araçları · `Esc`: aracı kapat |
| Ctrl+O · Ctrl+V · Ctrl+S | Aç · panodan yapıştır · kaydet |
| Ctrl+Z · Del · F | Geri al · listede seçili öğeyi sil · sığdır |

Öğeler listesinde bir ölçek referansına çift tıklarsan değerini değiştirebilirsin.

## Sorun giderme

- **X11 oturumunda açılmıyor ve "xcb" hatası veriyor:** `sudo apt install libxcb-cursor0`
- **Wayland'de pencere bozuk görünüyor:** `QT_QPA_PLATFORM=xcb sade-tarama` ile dene.

## Geliştirme

```bash
pip install -r requirements.txt pytest ezdxf pillow
pytest -q
```
Her `push` sonrası GitHub Actions testleri çalıştırır, programı derler ve Releases'a koyar.
