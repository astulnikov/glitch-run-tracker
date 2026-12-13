# Research sources and detail

Looked up on 2026-12-13. This is the detail behind [research.md](research.md): parts with prices,
link facts, prior art, reconstruction software, and what could not be verified.

Tags: **V** = the page was opened and states this; **S** = seen in a search-result snippet only;
**M** = from memory, unverified; **E** = estimate or arithmetic.

## 1. Parts and prices (looked up 2026-12-13)

| Part | Role | Key spec | Price | Tag / source |
|---|---|---|---|---|
| Seeed XIAO nRF52840 | MCU + BLE | 21 x 17.8 mm, 2 MB QSPI flash (P25Q16H), LiPo charger 50/100 mA, 5 uA deep sleep | $9.90 | V https://www.seeedstudio.com/Seeed-XIAO-BLE-nRF52840-p-5201.html |
| Seeed XIAO nRF52840 Sense | MCU + IMU | adds LSM6DS3TR-C (+-16 g, +-2000 dps: M) and microphone | $15.90 | V https://www.seeedstudio.com/Seeed-XIAO-BLE-Sense-nRF52840-p-5253.html |
| Seeed XIAO nRF54L15 Sense | MCU + IMU | BLE 6.0, 1.5 MB NVM, 6-axis IMU | $15.90 | V https://www.seeedstudio.com/XIAO-nRF54L15-Sense-p-6494.html |
| Seeed XIAO ESP32-C6 | MCU, Wi-Fi 6 + BLE | 4 MB flash, 15 uA deep sleep | $5.20 | V https://www.seeedstudio.com/Seeed-Studio-XIAO-ESP32C6-p-5884.html |
| Adafruit Feather nRF52840 Sense | MCU + sensors | 51 x 23 mm, LSM6DS3TR-C, LIS3MDL, BMP280 | $44.95 (out of stock) | V https://www.adafruit.com/product/4516 |
| SparkFun OpenLog Artemis | microSD logger | ICM-20948 to 250 Hz, charger | $59.95 | V https://www.sparkfun.com/sparkfun-openlog-artemis.html |
| TDK ICM-45686 | IMU, best fit for boots/skis/board | +-32 g, +-4000 dps, 0.42 mA, 8 kB FIFO (specs S; TDK page down) | chip ~$5.87 (S); EV board $36.69 | V https://www.digikey.com/en/products/detail/tdk-invensense/EV-ICM-45686/24883422 |
| TDK ICM-42688-P | IMU | +-16 g, +-2000 dps, 2 kB FIFO | chip ~$3.3-3.6 | S |
| ST LSM6DSV16X | IMU with on-chip fusion (SFLP) | +-16 g, +-4000 dps, 0.65 mA, 4.5 kB FIFO | SparkFun breakout $24.54 | V https://www.sparkfun.com/sparkfun-6dof-imu-breakout-lsm6dsv16x-qwiic.html |
| ST LSM6DSV320X / LSM6DSV80X | dual-range IMU | low-g +-16 g plus high-g to 320 g / 80 g; no hobby breakout found | ~GBP 4.35 / EUR 5.86 | S |
| Bosch BMI270 | IMU | +-16 g, +-2000 dps, 685 uA, -40..85 C | breakout ~$15-18 (S) | V https://www.bosch-sensortec.com/products/motion-sensors/imus/bmi270/ |
| CEVA BNO085 | 9-axis with on-chip fusion | rotation vector to 400 Hz; reported I2C hangs, yaw drift (S) | $29.50 | V https://www.adafruit.com/product/4754 |
| ADXL375 | high-g accelerometer | +-200 g | $31.95 | V https://www.adafruit.com/product/5374 |
| MMC5983MA | magnetometer | +-8 G, 0.4 mG RMS | $18.50 | V https://www.sparkfun.com/products/19921 |
| BMP390 | barometer | +-3 Pa relative, about +-0.25 m | $10.95 | V https://www.adafruit.com/product/4816 |
| W25Q128 breakout | 16 MB SPI NOR flash | 1.85 h of 6-axis int16 at 200 Hz (E) | $4.95 | V https://www.adafruit.com/product/5643 |
| W25Q512JV / W25N01GV | 64 MB NOR / 128 MB SPI NAND | NAND needs bad-block handling | ~$4-6 / ~$3-4 chips | M |
| LiPo 150 mAh | battery | 19.75 x 26 x 3.8 mm, 4.65 g | $5.95 | V https://www.adafruit.com/product/1317 |
| LiPo 400 mAh | battery | 36 x 17 x 7.8 mm, 8.2 g | $6.95 | V https://www.adafruit.com/product/3898 |
| u-blox NEO-M9N | GNSS, 25 Hz, 1.5 m | SparkFun U.FL board | $70.95 | V https://www.sparkfun.com/sparkfun-gps-breakout-neo-m9n-u-fl-qwiic.html |
| u-blox NEO-F10N | GNSS L1/L5 | 20 Hz single constellation | $41.50 | V https://www.sparkfun.com/products/24114 |
| u-blox ZED-F9P | RTK/PPK GNSS, raw output (M) | 0.01 m + 1 ppm | SparkFun $259.95; ArduSimple EUR 172 | S |
| Quectel LC29H HAT | dual-band L1+L5, 1-10 Hz; BS variant gives raw observations | per-variant rates unclear | AA $39.99 (V); DA $54.99 (S) | V https://www.waveshare.com/lc29h-gps-hat.htm?sku=25278 |
| Unicore UM980 / Septentrio mosaic-X5 | multi-band RTK | ArduSimple boards | EUR 223 / EUR 575 | S |
| Makerfabs ESP32 UWB DW3000 | UWB ranging board | | $43.80 | V https://makerfabs.com/esp32-uwb-dw3000.html |

Ready-made nodes:

| Device | Rate | Logging | Price | Tag / source |
|---|---|---|---|---|
| ST SensorTile.box PRO | LSM6DSV16X class | microSD, 480 mAh, BLE | $119.01 DigiKey | S |
| Axivity AX6 | 12.5-1600 Hz, +-16 g, +-2000 dps | 1024 Mb flash, IP68, 11 g, USB only | GBP 199 ex VAT | V https://axivity.com/product/2 |
| Movesense HR2 | 12.5-833 Hz, 9-axis | 3 Mbit EEPROM only; business customers | EUR 99 | V https://www.movesense.com/product/movesense-sensor-hr2/ |
| Movesense Flash | 9-axis | 128 MB | EUR 249 | S |
| WitMotion WT9011DCL | up to 200 Hz, BLE 5 | streaming only | $17-40 | S |
| SlimeVR V1.2 / Butterfly sets | | streaming only, open firmware | from $219 / $279 per set | V https://slimevr.dev/buy |
| Bangle.js 2 | no gyro | 8 MB flash, GPS, baro | GBP 99.60 | V https://shop.espruino.com/banglejs2 |

Loads on snow: Supej et al. 2018 measured boot and pelvis vibration with 50 g accelerometers at
5 kHz; most power at 1.5-8 Hz, a skidding band at 8.5-35 Hz
(V https://www.frontiersin.org/journals/physiology/articles/10.3389/fphys.2018.00204/full).
Band-limited peaks of roughly 10-13 g are inferred from its crest factors (E). So +-16 g is
marginal on boots, skis and board; fine on thigh, pelvis, chest.

Power (E): node average about 1.5-2.5 mA (IMU 0.4-0.9 mA, MCU wake on FIFO watermark ~0.1 mA,
flash writes 0.3-0.7 mA). LiPo derating about -15 % at -10 C and -35 % at -20 C (S). 150 mAh is
far more than a day; the risk in the cold is voltage sag on flash and radio pulses, so add
bulk capacitance. No LiPo charging below 0 C (M).

## 2. Link facts

- BLE throughput, Nordic to Nordic: 703-771 kbps on 1M PHY and 1328-1376 kbps on 2M with data
  length extension (V https://docs.nordicsemi.com/r/bundle/sds_s140/page/sds/s1xx/ble_data_throughput/ble_data_throughput.html).
- iOS: connection interval minimum 15 ms (V https://developer.apple.com/library/archive/qa/qa1931/_index.html);
  the app cannot choose interval, PHY or MTU, the accessory requests them
  (V https://developer.apple.com/forums/thread/770717); about 0.1 Mbps is a typical figure with
  185-byte MTU (V https://interrupt.memfault.com/blog/ble-throughput-primer). Connection limit:
  "there is a limit, but the numbers are not published" (V https://developer.apple.com/forums/thread/766537).
- Android: MTU 517 since Android 14 (V https://developer.android.com/about/versions/14/behavior-changes-all);
  `setPreferredPhy` is a recommendation (V https://developer.android.com/reference/android/bluetooth/BluetoothGatt);
  historical limit of 7 connections, OEM configurable (S).
- iOS background: `bluetooth-central` background mode, state restoration
  (V https://developer.apple.com/library/archive/documentation/NetworkingInternetWeb/Conceptual/CoreBluetooth_concepts/CoreBluetoothBackgroundProcessingForIOSApps/PerformingTasksWhileYourAppIsInTheBackground.html);
  `NSBluetoothAlwaysUsageDescription` required.
- Android: `BLUETOOTH_SCAN` / `BLUETOOTH_CONNECT` runtime permissions from API 31, `neverForLocation`
  (V https://developer.android.com/develop/connectivity/bluetooth/bt-permissions); foreground
  service type `connectedDevice` needs `FOREGROUND_SERVICE_CONNECTED_DEVICE`
  (V https://developer.android.com/develop/background-work/services/fgs/service-types);
  CompanionDeviceManager (V https://developer.android.com/develop/connectivity/bluetooth/companion-device-pairing).
- ESP-NOW: 250-byte payload (1470 in v2), 20 peers, 1 Mbps default, 214 kbps measured open air
  (V https://docs.espressif.com/projects/esp-idf/en/latest/esp32/api-reference/network/esp_now.html,
  https://docs.espressif.com/projects/esp-faq/en/latest/application-solution/esp-now.html).
  A phone cannot receive it (M).
- Nordic Enhanced ShockBurst: star, 8 pipes, 252-byte payload, 1-2 Mbps
  (V https://nrfconnectdocs.nordicsemi.com/ncs/latest/nrf/protocols/esb/index.html).
- SlimeVR nRF ("smol slime") trackers: modified ESB to a USB dongle, 40-60 h claimed, 7-12 m range,
  10-15 g (V https://docs.slimevr.dev/smol-slimes/).
- ANT: advanced burst 60 kbps (V https://docs.nordicsemi.com/r/bundle/nrf5_sdk_v17.1.0/page/ant_advanced_burst.html);
  ANT+ certification ended in 2025, never on iPhone (V https://dcrainmaker.com/2025/01/the-begining-of-the-end-for-ant-wireless.html).
- UWB: about 10 cm in line of sight; with a torso in the path median error grew from 4 cm to
  32 cm, 99th percentile 1.53 m (V https://pmc.ncbi.nlm.nih.gov/articles/PMC10575093). Phone access:
  Apple Nearby Interaction accessory protocol, Android Jetpack UWB on a few flagship phones
  (V https://developer.android.com/develop/connectivity/uwb). Ultra Inertial Poser uses 6 IMU+UWB
  nodes (V https://arxiv.org/abs/2404.19541).
- Time sync: Nordic radio beacons 20-220 ns
  (V https://devzone.nordicsemi.com/guides/short-range-guides/b/bluetooth-low-energy/posts/wireless-timer-synchronization-among-nrf5-devices);
  BLE connection anchor sync 4 us worst case between Nordic devices
  (V https://nrfconnectdocs.nordicsemi.com/ncs/latest/nrf/samples/bluetooth/conn_time_sync/README.html).
  32.768 kHz crystals: about -0.035 ppm/C^2 around 25 C (S, Microchip and CTS notes).
- Wired suits: Xsens Link 17 trackers on suit cabling, 240 Hz
  (V https://www.xsens.com/motion-capture/xsens-link-specifications); Rokoko Smartsuit Pro II
  sensors to a hub, 200 fps (V https://www.rokoko.com/products/smartsuit-pro).
- Regulatory: 47 CFR 15.23 home-built devices, five or fewer, not marketed
  (V https://www.law.cornell.edu/cfr/text/47/15.23); Bluetooth SIG qualification $12,000 for an
  Adopter member from 1 March 2026 (V https://www.bluetooth.com/fee-schedule/); MFi not needed
  for plain BLE (V https://mfi.apple.com/en/faqs); App Review wants the hardware needed to review
  (V https://developer.apple.com/app-store/review/guidelines/). CE RED and UKCA details: not verified.

## 3. Prior art

Research on snow:

| Paper | Setup | Result | Source |
|---|---|---|---|
| Fasel et al. 2016 | 7 IMUs at 500 Hz (shanks, thighs, sacrum, sternum, helmet) + helmet differential GNSS 50 Hz | centre of mass 0.08 m; joints 0.06-0.17 m; segment orientation ~2 deg accuracy, 6 deg precision; no magnetometer, heading from direction of travel | V https://www.mdpi.com/2072-4292/8/8/671 |
| Fasel et al. 2017 | 11 IMUs, no GNSS, indoor carpet vs Vicon | joint centres < 110 mm | V https://www.frontiersin.org/articles/10.3389/fphys.2017.00850/full |
| Gilgien et al. 2014 | helmet GNSS, 5 methods | only differential dual-frequency is sub-decimetre; standalone 1.9-12 m | V https://www.mdpi.com/1424-8220/14/10/18433 |
| Gloersen et al. 2018 | cross-country | standalone 10 Hz unit ~1 m, 1 Hz watch ~5 m horizontal | V https://www.frontiersin.org/journals/physiology/articles/10.3389/fphys.2018.01425/full |
| Yu et al. 2016 | 16 IMUs, 100 Hz | pelvis is the best single site for turn detection | V https://www.mdpi.com/1424-8220/16/4/463 |
| Ruiz-Garcia et al. 2021 | IMU on each ski behind the boot, 100 Hz | RMSE yaw 1.5, pitch 3.1, roll 3.4 deg on a simulator | V https://www.mdpi.com/1424-8220/21/7/2480 |
| SnowMotion 2024 | 5 IMUs trunk + legs, 60 Hz, BLE to phone | r > 0.95 vs Vicon | V https://www.mdpi.com/1424-8220/24/12/3975 |
| Groh et al. 2016 | one IMU behind the front snowboard binding, ~200 Hz | trick detection and classification 90-93 % | V https://www5.informatik.uni-erlangen.de/Forschung/Publikationen/2016/Groh16-WTC.pdf |
| Supej 2010; Krueger & Edelmann-Nusser 2010 | inertial suit + RTK / DGPS | few-degree agreement with video | V (abstract records) https://lida.sport-iat.de/svd/Record/4018648 , https://lida.sport-iat.de/svd/Record/4020666 |

Products: Carv 2 is a clip on the boot power strap with accelerometer + gyro only, $249/yr
(V https://getcarv.com/blog/introducing-carv-2). Snowcookie/SKEO used chest + two ski sensors
(V press release), reported out of business (S). Sony mocopi: 6 IMUs, learned model
(V https://www.sony.co.jp/en/Products/mocopi-dev/en/documents/Home/Aboutmocopi.html). Protern.io:
back-worn dual-band GNSS at 10 Hz (S). PIQ, Trace, Cerevo XON: discontinued or presumed so (S/M).

Open source:

| Project | Licence | Reusable |
|---|---|---|
| SlimeVR-Tracker-nRF | MIT / Apache-2.0 (V repo has both licence files) | Zephyr firmware with drivers for ICM-45686, ICM-42688, LSM6DSV, LSM6DSO, BMI270 and VQF fusion (V file tree) |
| SlimeVR-Tracker-ESP | MIT / Apache-2.0 | ESP firmware, many IMU drivers |
| SlimeVR-Server | MIT / Apache-2.0 | Kotlin/Java skeleton model, BVH export |
| SlimeVR-Tracker-nRF-PCB | no licence stated | do not copy |
| Chordata notochord | GPLv3; project looks unmaintained | ideas only |
| Mesquite Mocap | GPL | ideas only |
| OpenSenseRT | no licence file | ideas only |
| VQF | MIT | orientation filter, offline variant |
| x-io Fusion | MIT | orientation filter |
| OpenSim / OpenSense | Apache-2.0 | inverse kinematics from IMU orientations |
| GTSAM | BSD | IMU preintegration + GNSS smoothing |
| RTKLIB | BSD-2-Clause | PPK |
| Kable (KMP BLE) | Apache-2.0 | BLE client for Android and iOS from shared Kotlin |
| DIP, TransPose, PIP | GPL-3.0, need SMPL (non-commercial) | comparison only |
| TIP, MobilePoser | CC BY-NC | comparison only |

## 4. Reconstruction notes

- VQF: 6-axis and 9-axis, offline variant ~20 % better, accelerometer low-pass with a 3 s time
  constant (V https://arxiv.org/abs/2203.17024). x-io Fusion rejects acceleration but recovers
  toward the accelerometer under prolonged acceleration (V https://github.com/xioTechnologies/Fusion).
  Inference: a carve of several seconds pulls "up" toward the lean; aid with GNSS-derived
  acceleration or run a GNSS/INS smoother. No ski-specific measurement of this error was found.
- OpenSense validation: 3-6 deg median RMS for most joints over 10 min; magnetic disturbance
  worst at the feet (V https://pmc.ncbi.nlm.nih.gov/articles/PMC8859896/). Calibration choice
  changes results by up to 24 deg depending on task (V https://pmc.ncbi.nlm.nih.gov/articles/PMC10534374/).
- Phone PPK with RTKLIB on vehicle dashboards: 1.21 m median, 6.5 m 95th percentile
  (V https://pmc.ncbi.nlm.nih.gov/articles/PMC9144685/). Android raw GNSS
  (V https://developer.android.com/develop/sensors-and-location/sensors/gnss).
- SMPL and AMASS are non-commercial (V https://smpl.is.tue.mpg.de/modellicense.html,
  https://amass.is.tue.mpg.de/license.html).
- Formats: BVH (V https://research.cs.wisc.edu/graphics/Courses/cs-838-1999/Jeff/BVH.html), glTF
  animation (V https://github.khronos.org/glTF-Tutorials/gltfTutorial/gltfTutorial_007_Animations.html),
  Filament renderer Apache-2.0 (V https://github.com/google/filament).

## 5. Not verified

iOS and Android exact BLE connection caps; iPhone 2M PHY behaviour; ESP32 and DW3000 current
tables; TDK and ST datasheet figures (vendor pages failed); gyro bias over temperature; LC29H
per-variant raw output and rates; Movella DOT price and status; Rokoko sensor count; any measured
orientation error of consumer filters during real carving; any measured magnetic error near ski
edges and bindings; CE RED / UKCA obligations; phone PPK accuracy while worn by a skier.
