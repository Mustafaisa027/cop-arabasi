# Çöp arabası

T3 Gemstone O1 (TI AM67A) üzerinde 5 servolu robot kol denemeleri: servo sürücü, IMX219 kamera
ve edge AI hızlandırıcısında yüz algılayıp tabanı yüze çeviren takip programı.

## Dosyalar

| Dosya | Ne yapar |
|---|---|
| `servo.py` | sysfs PWM ile 360° servoları süreyle sürer, süreden açı tahmin eder (yazılımsal enkoder) |
| `ai_yuz.py`, `ai.sh` | kamera → donanım ISP → yüz algılama (C7x/TIDL), isteğe bağlı taban takibi |
| `takip.py` | aynı takibin yalnızca CPU ile çalışan hali (kamera ayarları da burada) |
| `onizleme.py` | odak ayarı için CPU ile canlı önizleme |
| [`cop-tespit/`](cop-tespit/README.md) | beş sınıflı çöp tespiti: eğitim, C7x için derlenmiş model, test sonuçları ve kart uygulaması |

## Bağlantılar

| Servo | GPIO | Header pini |
|---|---|---|
| taban | 5 | 29 |
| omuz | 14 | 8 |
| dirsek | 6 | 31 |
| bilek | 13 | 33 |
| tutucu | 12 | 32 |

Servolar ayrı 6 V regülatörlerden beslenir; regülatör GND'si Gemstone GND ile ortaktır.

## Kurulum

`/boot/uEnv.txt` içindeki `overlays=` satırına (dosya adları `k3-am67a-t3-gem-o1-` ile başlar):
`pwm-ecap0-gpio12`, `pwm-epwm0-gpio5-gpio14`, `pwm-epwm1-gpio6-gpio13`, `edgeai-apps`, `csi0-imx219`.

Paket: `t3-gem-o1-edgeai`.

PWM'i root olmadan sürmek için `/etc/udev/rules.d/61-pwm.rules`:

```
SUBSYSTEM=="pwm", ACTION=="add|change", RUN+="/bin/sh -c 'chgrp -R gpio /sys%p; chmod -R g+rwX /sys%p'"
```

## Kullanım

```
./servo.py turn taban sol 0.2   # 0.2 sn yavaş dön
./servo.py zero taban           # şu anki konum 0°
./servo.py go taban 20          # -30..+30 derece
sudo ./ai.sh                    # canlı yayın ve yüz algılama
sudo ./ai.sh --drive --flip     # tabanla takip
```

## Sınırlar

- Servolar 360° (sürekli dönen) olduğu için konum geri bildirimi yok; açı yalnızca tahmindir.
  Yalnızca taban kalibre edildi (yaklaşık 1,7 sn = 90°).
- Takip yönü (`--flip`) henüz doğrulanmadı.
- `ai.sh` çalışırken `kill -9` kullanmayın: AI çekirdeği yeniden başlatana kadar kullanılamaz kalır.
