# Node hardware

One node design, built in two steps. Step 1 uses ready-made modules wired by hand, to get data on
snow quickly. Step 2 is a small custom board, designed once the first runs show what matters.

Markers used below: **confirmed** = read on the vendor's page; **from memory** = not checked;
**estimate** = our own arithmetic or judgement.

## Step 1: parts for one node

About $40 per node plus tools. Prices are US list prices looked up in December 2026.

| # | Part | Why | Price |
|---|---|---|---|
| 1 | [Seeed XIAO nRF52840 **Sense**](https://www.seeedstudio.com/Seeed-XIAO-BLE-Sense-nRF52840-p-5253.html) | Processor, radio, motion sensor (LSM6DS3TR-C), battery charger | $15.90 |
| 2 | [Adafruit microSD breakout, 3 V only (4682)](https://www.adafruit.com/products/4682) | Storage. No regulator, so it runs from the XIAO's 3.3 V | $3.50 |
| 3 | microSD card, 8 to 32 GB, formatted FAT32 | An hour of logging is about 20 MB | $6-10 |
| 4 | [LiPo cell 150 mAh, 3.7 V, with protection](https://www.adafruit.com/product/1317) | Power | $5.95 |
| 5 | Miniature slide switch | Battery on/off. The XIAO has none | ~$1 |
| 6 | Capacitor 100 µF, 6.3 V or more (optional) | Holds the supply up during card writes in the cold | ~$0.50 |
| 7 | 30 AWG silicone wire, heat-shrink | Six short connections and battery leads | ~$3 |
| 8 | Case and strap | Mounting | ~$4 |
| 9 | USB-C data cable | Charging, firmware, copying files | ~$3 |

- Buy the **Sense** version of the XIAO. The plain one has no motion sensor.
- Cards must be **32 GB or smaller and FAT32**, formatted with the SD Association's formatter (see
  [firmware.md](firmware.md#formatting-cards)). The firmware's card library is built without exFAT
  support, which is what larger cards use.
- Do not use the common 5 V "Arduino SD module" with a regulator and level-shifter chip. On 3.3 V
  the card is under-powered. A microSD-to-SD adapter with wires soldered to its contacts works and
  is the smallest option.
- For the first on-snow test build three nodes and keep a fourth XIAO as a spare.

## Wiring

Six wires between the two boards, plus the battery through the switch. The motion sensor is on
the XIAO already.

| XIAO pad | microSD breakout pad | Purpose |
|---|---|---|
| 3V3 | 3V | Power, 3.3 V |
| GND | GND | Ground |
| D8 | CLK | Clock |
| D9 | SO | Data from card |
| D10 | SI | Data to card |
| D7 | CS | Card select |

```
              XIAO nRF52840 Sense                      microSD breakout
            +---------------------+                   +----------------+
            |                 3V3 |-------------------| 3V             |
            |                 GND |-------------------| GND            |
            |          D8  (SCK)  |-------------------| CLK            |
            |          D9  (MISO) |-------------------| SO             |
            |          D10 (MOSI) |-------------------| SI             |
            |          D7         |-------------------| CS             |
            |                  5V |  not connected    | DET  not conn. |
            |                     |                   +----------------+
            |  underside:         |        optional 100 µF across 3V and GND,
            |   BAT+   BAT-       |        minus leg on GND
            +----|-------|--------+
                 |       |
              [switch]   |
                 |       |
            red (+)   black (-)
               LiPo 150 mAh
```

- **Pin functions are confirmed** from Seeed's and Adafruit's pages: D8 clock, D9 and D10 data, the
  breakout's labels, 3 V only, pull-up resistors already on the breakout.
- **D7 for card select is our choice.** It sits next to D8, so the wires form one ribbon. Another
  pad works if `SD_CS_PIN` in `firmware/node_logger/config.h` is changed to match.
- **Pad positions are not confirmed.** Wire by the labels printed on Seeed's pinout picture, not by
  the positions in the sketch above. The location of the battery pads (underside) is from memory.
- **Battery polarity:** reversed polarity damages the board. Check with a multimeter before the
  first power-on.
- **Never feed the breakout 5 V or raw battery voltage.** Adafruit's guide says that damages cards.
- **Charging:** the XIAO charges at about 50 mA by default (confirmed), which suits a 150 mAh cell.
  The switch must be on for the battery to charge over USB.
- **Capacitor:** not required. It is a precaution for nodes that sit at outside temperature, where
  a cold cell delivers current bursts poorly. Fit it on boot and board nodes, or add it later if
  logs show write errors or restarts in the cold.

## Assembly order

1. Flash the firmware and check the bare XIAO over USB first (see [firmware.md](firmware.md)).
2. Solder the six wires to the breakout, keep them under 5 cm.
3. Insert a FAT32 card, plug in USB and confirm the card appears as a drive.
4. Add the switch and battery. Unplug USB, switch on, and look for 2 seconds of steady
   red followed by a short red flash every 2 seconds.
5. Record a minute, plug in, copy the file and decode it.
6. Only then put the node in a case or seal it.

## Sealing

A printed case or clear heat-shrink sealed at the ends is the better choice for the first nodes,
because the first build will probably need changes. Potting in silicone is fine once the design is
settled:

- Use **neutral-cure or electronics-grade** silicone. Bathroom silicone that smells of vinegar
  releases acid that corrodes solder joints.
- Keep these free: the **USB-C port**, the **reset button**, the **slide switch** and the
  **card slot contacts**.
- Do not encase the **battery** rigidly; pouch cells swell a little with age.
- On boot and board nodes, fix the board to a **rigid base plate** first. A soft layer between the
  sensor and what it is mounted on acts as a spring and distorts readings.
- Amount: about 10 to 15 ml per node for a cast block (estimate), about 5 ml for a brushed coat.

## Where to mount

| Node | Place | Notes |
|---|---|---|
| Shin (skiing) | Flat inner-front face of the shinbone, a few centimetres above the boot cuff | Little muscle there, so the node moves with the bone. Not under the boot tongue or power strap |
| Board (snowboard) | On the board next to the front binding | Soft boots let the shin move against the board, so a shin node cannot replace it |
| Pelvis | Small of the back, on the belt line | The best single place for turn detection |
| Chest | Breastbone | |
| Thigh | Outer side, mid-thigh | Soft tissue moves here; strap firmly |
| Helmet | Top or back of the helmet | Later carries the GPS receiver too |

- A ski boot is stiff sideways, so the shin's lean follows the ski's edge angle closely (estimate:
  within a few degrees). Fore-aft ski angle is not visible from the shin, because the ankle flexes
  inside the boot.
- Strap nodes snugly. If one slides or rotates during the day, repeat the standing calibration
  pose before the next run.
- Nodes under clothing stay warm, which is good for the battery and for clock stability.

## Step 2: custom board (planned)

To be designed after the first runs, using what they show about sensor range and sample rate.

| Block | Plan |
|---|---|
| Processor and radio | Plain XIAO nRF52840 used as a module, or the bare nRF52840 module |
| Motion sensor | TDK ICM-45686: up to 32 g and 4000 degrees/s, for boots, skis and boards |
| Storage | SPI NAND flash, 256 MB (W25N02KV), soldered: no card contacts to shake loose |
| Battery | 150 to 400 mAh LiPo, charged over USB-C |
| Extras | Barometer on the pelvis or helmet node; one node acts as time master |

Datasheet figures for the ICM-45686 could not be opened on the vendor's site during research and
come from distributor listings.
