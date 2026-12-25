# Node firmware

`firmware/node_logger` is an Arduino sketch for the Seeed XIAO nRF52840 Sense. It turns the board
into a stand-alone motion logger: it samples the on-board motion sensor 416 times a second and
writes everything to a microSD card. There is no radio in this version.

> **State of this code.** It compiles without warnings for the XIAO nRF52840 Sense (Seeed nRF52
> Boards 1.1.13, arduino-cli 1.6.0; 71 kB, 8 % of flash), and the file format has a passing
> round-trip test. It has run on **one wired node**: upload, self-check, the card as a USB drive on
> a Mac, card format, and a first 70-second recording on battery that decoded without a single
> gap or error, and two more that were stopped by switching off. Results are under "First recording
> on hardware" below. Not tested yet: long recordings, cold, and more than one node.

## Build and flash

Board package: **Seeed nRF52 Boards** (version 1.1.13 at the time of writing). Do not use
"Seeed nRF52 mbed-enabled Boards"; the sketch depends on libraries that only the first one ships.

### Arduino IDE

1. *Settings → Additional boards manager URLs*:
   `https://files.seeedstudio.com/arduino/package_seeeduino_boards_index.json`
2. *Boards Manager*: install **Seeed nRF52 Boards**.
3. *Tools → Board*: **Seeed XIAO nRF52840 Sense**.
4. Open `firmware/node_logger/node_logger.ino` and upload.

A board fresh from the factory does not answer the upload tool's request to restart into its
bootloader, so the first upload fails with "No data received on serial port". Press the reset
button twice quickly: the board shows up as a `XIAO-SENSE` drive, and the upload then works. Once
this firmware is on it, later uploads need no button.

### Command line

```bash
arduino-cli config add board_manager.additional_urls https://files.seeedstudio.com/arduino/package_seeeduino_boards_index.json
```

```bash
arduino-cli core update-index
```

```bash
arduino-cli core install Seeeduino:nrf52
```

```bash
arduino-cli compile --fqbn Seeeduino:nrf52:xiaonRF52840Sense firmware/node_logger
```

```bash
arduino-cli upload --fqbn Seeeduino:nrf52:xiaonRF52840Sense -p <port> firmware/node_logger
```

The sketch uses two libraries that come with the board package: **SdFat - Adafruit Fork** (2.2.1)
and **Adafruit TinyUSB** (1.7.0). Nothing has to be installed from the Library Manager.

On macOS the board package's last build step can fail in two ways, both after the code itself has
compiled:

- `exec: "python": executable file not found`: the package calls `python`, and macOS only has
  `python3`. Put a link named `python` that points to `python3` in a folder on your `PATH`.
- `Click will abort further execution because Python was configured to use ASCII`: run the build
  with `LC_ALL=en_US.UTF-8` set.

If an upload fails because the board does not answer, press the reset button twice quickly. That
puts it in bootloader mode, where it accepts uploads.

## Using a node

The node has no buttons. Its mode depends on USB power when it starts.

| At start-up | Mode | What it does |
|---|---|---|
| No USB power | **Logging** | Creates the next `LOGnnnnn.GRL` on the card and records until power is cut |
| USB power | **Docked** | Does not record. The card appears on the computer as a drive |

Plugging or unplugging USB restarts the node into the other mode. A USB charger without a computer
also counts as USB power, so a node does not log while charging.

- **Start recording:** switch the node on with nothing plugged in, and wait for the steady red.
- **Stop recording:** switch it off or plug it in. At most the last 2 seconds are lost on a
  power cut.
- **Copy files:** plug into a computer, copy the `.GRL` files, delete them from the card if you
  like, eject the drive, unplug.
- **Which card is which:** the node writes `NODE.TXT` with its device identifier on first use.

### LED

At every start, on battery or on USB, the LED first shows **red, green and blue in turn** for
half a second in all. That only says the node has power and its LED works. A node that shows
nothing when power is applied has no power.

On battery the LED then stays dark for about 2 seconds and shows **steady red for 2 seconds**:
the first samples are on the card and would survive a power cut. This is the moment to check a
node before it goes under clothing. After that:

| Pattern (repeats every 2 s) | Meaning |
|---|---|
| One short red flash | Recording: samples were stored within the last second |
| Two red flashes | Card problem: missing, not FAT32, wiring, or a failed write |
| Three red flashes | Motion sensor not answering |
| Four red flashes | Card and sensor answer, but no samples are arriving |
| Blue, 1 s on, 1 s off | Docked, card available as a drive |

- Recording is shown in red so that every node behaves the same: the first node's green does
  not light. Errors are always a series of flashes, so one short flash only ever means recording.
- The recording flash stops within a second if samples stop being stored, whatever the cause.
- In logging mode the node retries a failed card or sensor every 5 seconds. It does not yet restart
  a sensor that answers but delivers no samples.
- The flash is 100 ms long. If it is hard to see in sunlight, raise `LED_LOGGING_FLASH_MS` in
  `config.h`.
- On the first node, green is invisible and blue very dim, on USB as well as on battery, while
  red is bright. Its supply is a normal 3.31 V and every LED pin reads the level it is driven to,
  so the cause is on the board between the pins and the LED, or over the LED. Recording signals
  are red for this reason; its docked signal, blue, is barely visible.

### Self-check over USB

While docked, open a serial monitor on the node's port and press any key. It prints the device
identifier, whether the crystal clock started, the card size, one accelerometer reading (the three
values together should amount to about 1 g for a node at rest), how many reads, writes and errors
the computer has caused on the card, and the battery voltage. `F` starts a card format instead,
see below.

The report also shows the processor's own supply voltage, which should be about 3300 mV. Green
and blue LEDs need nearly 3 V, so a low supply would show first as dim green and blue.

Press `L` for an LED test: red, green, blue and then all three stay on for 3 seconds each. The
console also says which pins read as driven, so a pin shorted to something shows up there.

### Formatting cards

Format cards with the node itself, or with the SD Association's "SD Memory Card Formatter". Do not
use macOS Disk Utility.

A card the node cannot use still shows its size in the self-check, so check the format, not just
the size. Two cards so far would not have worked as bought or as erased:

- One came with a GUID partition table and five partitions macOS did not recognise, apparently
  left over from some device image.
- Disk Utility's "MS-DOS (FAT)" erase of that card kept a GUID partition table, with an EFI
  partition ahead of the FAT32 volume. The card library in the board package reads only the older
  Master Boot Record scheme, so the node would not find the volume. Disk Utility offers a "Master
  Boot Record" scheme only when the whole device is selected, and it chose 8 KB clusters.

To format with the node, which also works for a card sealed inside it:

1. Plug the node in and eject its drive on the computer.
2. Open a serial monitor on the node's port and press `F`.
3. Type `ERASE` and press Enter. Anything else cancels, as does waiting 30 seconds.

Everything on the card is erased. The node then writes `NODE.TXT` and offers the card to the
computer again. If the drive does not reappear by itself, unplug the node and plug it in again;
in the one test so far the Mac did not remount it until asked.

Why it matters: when a FAT32 card is attached, macOS reads its whole allocation table before the
drive is usable, and gives up after 20 seconds. Through the node that read runs at roughly
0.4 MB/s. The 8 GB card tested had 4 KB clusters and a 7.5 MB table: mounting took 18.7 seconds,
which leaves almost no margin. The node's formatter uses the SD standard layout, 32 KB clusters on
cards from 1 to 32 GB, which makes the table 8 times smaller on a card of that size. After
formatting the same card with the node, mounting took 3.1 seconds.

If a card does not appear, or appears and vanishes after 20 seconds, this is the cause.

One other cause was found and fixed: on a cold plug-in the node could show up as a serial port
only, with no drive at all. The computer had read the node's list of USB functions before the
drive was added to it. The node now always re-announces itself after adding the drive. With the
fix, the drive appeared on a cold plug-in and after a firmware upload.

Larger cards have larger tables at the same cluster size. A 32 GB card as bought (16 KB clusters,
a table of about 7.6 MB) took 19.0 seconds to mount through a second node: it mounted, with one
second to spare. After formatting with the node (32 KB clusters, half that table) the same card
mounted in 10.0 seconds. Cards of 8 GB or less leave much more margin.

### Aligning nodes in time

Each node timestamps with its own clock, which starts at zero at power-on. To put several nodes on
one timeline:

1. Switch all nodes on.
2. Hold them together as one solid bundle (a rubber band around them, or a snug box) and move the
   bundle about for 5 seconds: turn it and shake it, irregularly.
3. Mount them and ride.
4. At the end, before switching off, take them off, bundle them and move them together again.

Then, with one log file per node:

```bash
python3 tools/align_logs.py PELVIS.GRL LEFT.GRL RIGHT.GRL --out alignment.json --csv-dir aligned/
```

The first file is the reference. For every other node the tool prints a clock offset and drift,
and a score for each of the two matches. It writes them to the JSON file, and writes one CSV per
node with an added column of common time.

- **The bundle must be solid.** The tool compares how strongly each node rotates and accelerates.
  Nodes that move as one body rotate identically, whatever way each is turned. Nodes rattling
  loose in a box do not.
- **Irregular movement matches best.** A steady rhythm looks the same one beat later.
- **Timing of the shared movement.** By default the tool searches the first 300 seconds after
  each node's switch-on, and the last 300 seconds of the reference recording, but never more than
  40 % of the reference recording, so short tests work too. Use `--window` to change that. The
  other nodes must still be recording at the second shared movement.
- **Score.** Near 1 means the nodes moved as one; unrelated movement scores below 0.2. Below 0.5
  the tool prints a warning and exits with status 1.
- **Drift needs time.** Each match can be off by a few milliseconds, so drift is only known well
  when the two shared movements are minutes apart: the tool prints how well. A drift above
  100 parts per million is more than two crystal clocks differ; the tool then warns, takes drift
  as zero and keeps the offset from the first match.
- **Without a second shared movement** the offset is still found, and drift is taken as zero.

**Knocks, for nodes that cannot be held together,** such as one fixed to a snowboard. With all
nodes mounted, give four or five sharp knocks at irregular intervals: hop and land hard with the
board strapped on, or strike the board near a binding. Do it again before switching off. Every
node feels each knock within a millisecond or two, and the tool finds the clock difference at
which most of them coincide.

- `--method auto` (the default) tries shared movement first and knocks when that fails;
  `--method knocks` or `--method movement` forces one.
- A knock is acceleration jumping at least 1.5 g above its surroundings; `--knock-g` changes that.
  At least three knocks must coincide.
- Irregular spacing matters, as with movement: evenly spaced knocks also line up one knock later.

How well this works is known only in part:

| Test | Result |
|---|---|
| Three simulated nodes, each with its own switch-on time, clock error, sample rate and orientation | Offset right to under 0.1 ms, drift to about 1 part per million |
| A real recording against a copy of itself with a shifted, drifting clock, another sample rate, turned axes and added noise | Right to 0.1 to 0.4 ms at the matched moments; scores 0.98 to 1.00 |
| Two unrelated real recordings | Scores 0.18: correctly flagged |
| Two simulated nodes that never move together, sharing only five knocks at the start and four at the end, one feeling them half as hard | Offset right to 0.06 ms, drift to under 1 part per million. Movement alone fails on them, as it should |
| Two real nodes moved together, 50-second test (19 December 2026) | Shared movement found clearly: score 0.99, against 0.1 to 0.3 where the nodes moved apart. Offset consistent to about 1 ms over the 12 seconds of shared movement; pieces of 4 seconds scatter by 3 to 5 ms. Drift not measurable in so short a test |

Two real nodes held together agree less closely than a node and its own replayed copy: their
movement correlates at 0.93 to 0.96 rather than 0.99 or more, so a single match is good to a few
milliseconds rather than a fraction of one. That is within the target for body reconstruction.

Knock matching has not been tried on real nodes yet: the two-node test contains shakes, not knocks.

What is still open: drift over a real session, with shared movements minutes apart, and a check
against something independent of the matching, such as a sharp tap on both nodes mid-recording.

## Settings

All in `firmware/node_logger/config.h`:

| Setting | Default | Meaning |
|---|---|---|
| `SD_CS_PIN` | 7 | The XIAO pad wired to the breakout's CS |
| `SD_SPI_MHZ` | 8 | Card bus speed while logging; lower it if long wires cause card errors |
| `SD_SPI_MHZ_DOCKED` | 16 | Card bus speed as a USB drive. At 8 a Mac dropped the drive, see "Formatting cards" |
| `IMU_WATERMARK_SETS` | 32 | Samples the sensor collects before waking the processor (77 ms) |
| `STORAGE_SYNC_MS` | 2000 | How much data a power cut can cost |
| `LED_LOGGING_FLASH_MS` | 100 | Length of the red recording flash |
| `LED_LAMP_TEST_MS` | 150 | Length of each of the three colours shown at start |
| `LOW_BATTERY_MV` | 0 (off) | Stop logging below this voltage. Enable only after checking the battery reading against a multimeter |

Sample rate and ranges are fixed in `imu_lsm6ds3.cpp`: 416 Hz, ±16 g, ±2000 degrees/s.

## How it works

```
sensor chip                    processor                           card
+-----------+   interrupt at  +--------------------------------+   +---------+
| samples   |   32 sets       | capture clock at the interrupt |   | LOGnnnnn|
| at 416 Hz |---------------->| read the buffered sets         |-->| .GRL    |
| into its  |   I2C read      | write one batch record         |   |         |
| buffer    |<----------------| every 2 s: flush to card       |   +---------+
+-----------+                 | every 10 s: health record      |
                              +--------------------------------+
```

- **The sensor keeps time, not the processor.** The sensor samples by itself at a steady rate into
  an internal buffer of 341 sample sets (0.8 s; buffer size from memory of the datasheet). The processor only empties it. A slow card write
  therefore delays nothing and loses nothing, as long as it is shorter than 0.8 s.
- **Timestamps.** A hardware timer counts microseconds from the board's 32 MHz crystal. When the
  sensor's buffer reaches 32 sets it raises an interrupt, and the timer value at that instant is
  captured. That pins one known sample to a precise time (an "anchor"), about 13 times a second.
  Times of the samples in between are interpolated on the laptop, which also yields the sensor's
  true sample rate. The sensor's own clock is only nominally 416 Hz.
- **Anchors are only used when they are certain.** An interrupt that came before the previous read
  of the buffer does not identify a sample, so that batch is stored without an anchor. Every batch
  also stores the time its read started, as a second, coarser reference.
- **Nothing is hidden.** Buffer overruns, card errors, sensor errors and clock problems are
  counted and written into the file, so the laptop can tell good stretches from bad ones.

Source files:

| File | Role |
|---|---|
| `node_logger.ino` | Sketch entry point; hands over to `logger_app.cpp` |
| `logger_app.cpp` | Modes, the logging loop, record writing |
| `imu_lsm6ds3.cpp` | Motion sensor driver |
| `timebase.cpp` | Microsecond clock on the crystal |
| `storage.cpp` | Card and log files |
| `usb_drive.cpp` | Card as a USB drive when docked |
| `status_led.cpp` | LED patterns |
| `log_format.h` | The file format, shared with the laptop test |
| `config.h` | Settings |

## Log file format (version 1)

Defined in `firmware/node_logger/log_format.h`; decoded by `tools/decode_log.py`. Change both and
this section together.

A file is a sequence of records. All numbers are little-endian.

| Offset | Size | Field |
|---|---|---|
| 0 | 1 | Sync byte `0xA5` |
| 1 | 1 | Record type |
| 2 | 2 | Payload length `n` |
| 4 | n | Payload |
| 4+n | 2 | CRC-16/CCITT-FALSE over bytes 1 to 3+n |

A reader that meets a bad sync byte or CRC scans forward to the next valid record, so damage costs
only the records it touches.

**Header (type 1)**, first record of every file, 46 bytes:

| Field | Type | Meaning |
|---|---|---|
| magic | 4 bytes | `GRL1` |
| formatVersion | u16 | 1 |
| firmwareVersion | u16 | major × 256 + minor |
| deviceId | u64 | The chip's factory identifier |
| imuType | u8 | 1 = LSM6DS3TR-C |
| reserved | u8 | |
| odrHzX10 | u16 | Nominal sample rate × 10 |
| accelRangeG, gyroRangeDps | u16, u16 | Full-scale ranges |
| accelNanoGPerLsb | u32 | Scale of one accelerometer count, in billionths of a g |
| gyroMicroDpsPerLsb | u32 | Scale of one gyroscope count, in millionths of a degree/s |
| tickHz | u32 | Timestamp resolution: 1 000 000 |
| watermarkSets | u16 | Buffer level that raises the sensor's interrupt |
| fileIndex | u32 | The number in the file name |
| resetReason | u32 | The processor's reset-reason register at start-up |

**Motion batch (type 2)**, 26 bytes plus 12 per sample set:

| Field | Type | Meaning |
|---|---|---|
| firstSetIndex | u32 | Number of sets read from the sensor before this batch, since power-on |
| readUs | u64 | Clock just before the buffer level was read |
| anchorUs | u64 | Clock when the buffer reached the watermark |
| anchorIndex | u16 | Which set of this batch was the newest at `anchorUs` |
| setCount | u16 | Sets in this record |
| flags | u8 | bit 0: anchor fields are valid; bit 1: samples were lost before this batch |
| reserved | u8 | |
| sets | 12 × setCount | Per set: gyro x, y, z then accel x, y, z, each a signed 16-bit count |

`firstSetIndex` counts sets whether or not they reached the card, so a jump in it says exactly how
many sets are missing and timing stays intact across the hole. After bit 1 the count of lost
samples is unknown and a new timing segment starts.

**Health (type 3)**, every 10 s, 30 bytes: `timeUs` u64, `batteryMv` u16, `imuTempRaw` i16
(256 counts per °C, zero at 25 °C), `fifoOverruns` u32, `storageErrors` u32, `droppedSets` u32,
`imuBusErrors` u32, `flags` u8 (bit 0: clock is on the crystal), reserved u8.

**Event (type 4)**, 14 bytes: `timeUs` u64, `code` u16, `arg` u32.

| Code | Event | arg |
|---|---|---|
| 1 | Log start | 1 if the crystal started |
| 2 | Sensor buffer overrun | Overruns so far |
| 3 | Sensor buffer did not report a set boundary | The reported position |
| 5 | Low battery, logging stopped | Millivolts |
| 6 | USB attached, logging stopped | |
| 7 | Crystal clock had stopped and was restarted | |
| 8 | Sensor stopped answering | Bus errors so far |
| 9 | Card recovered after errors | Sets dropped so far |

## Decoding

```bash
python3 tools/decode_log.py LOG00001.GRL --csv run.csv
```

Prints the header, record counts, damage found, each timing segment with its measured sample rate,
battery and temperature range, and every event. The CSV has one row per sample: segment, set
index, time in microseconds, acceleration in g and rotation rate in degrees per second.

Three lines per segment describe the timing:

- **Time-mark jitter** compares each anchor with the line through its two neighbours, so slow
  drift of the sensor's sample rate cancels out. It should be a few tens of microseconds at most.
  An anchor tied to the wrong sample would show up as about a thousand.
- **Sample rate at start and at end** shows how much the sensor's own clock drifted during the
  recording.
- **Buffer read started ... after the newest sample** shows how promptly the node empties the
  sensor's buffer. It is not a check of the anchors.

## Tests

```bash
python3 tools/test_decode_log.py
```

Compiles `tools/gen_test_log.cpp` together with the firmware's `log_format.h`, writes a synthetic
log that includes a damaged record, stray bytes, a buffer overrun and a cut-off last record, and
checks what the decoder makes of it: every value, and every sample time to within 10 µs. This
covers the format and the decoder only, not the firmware's behaviour on a board.

```bash
python3 tools/test_align_logs.py
```

Simulates nodes that are shaken together near the start and the end of a session and move
separately in between, and checks that `align_logs.py` recovers each node's clock offset and
drift, flags a node that was not part of the shake, and handles a recording too short for a drift
estimate. This covers the method on idealised data only.

## First recording on hardware

One node, 70 seconds on battery at room temperature, stopped by plugging in USB (19 December 2026).

| What | Result |
|---|---|
| File | 398 kB, no damaged records, 0 overruns, 0 card errors, 0 dropped sets, 0 sensor bus errors |
| Samples | 30 334, none missing |
| Sample rate | 432.15 Hz, not the nominal 416 Hz: this sensor's own clock runs 3.9 % fast |
| Rate drift | 432.140 Hz at the start, 432.165 Hz at the end, while the sensor cooled from 22.2 to 20.5 °C |
| Time-mark jitter | 2 µs standard deviation, 16 µs worst, over 928 anchors |
| At rest | Acceleration 1.02 g in total; rotation rate within 2.5 degrees/s of zero on every axis |
| Movement | Turning the node onto its sides and shaking it show up as expected; a hand shake reached 15.8 g on one axis, just under the 16 g limit |

What this confirms:

- **TIMER4 is free** and the crystal clock runs: timestamps are steady to microseconds.
- **The sensor's interrupt fires when the buffer holds exactly 32 sets.** Every batch read after an
  interrupt held exactly 32 sets, and the time per sample between consecutive anchors varied by
  under one microsecond although anchors were 32, 37 or 38 samples apart.
- **Long I2C reads return consecutive buffer words**, and each set is gyroscope then
  accelerometer: gravity appears only in the accelerometer columns.
- **The measured sample rate must be used, never the nominal one.** The decoder already does this.

Two things the recording showed that were not expected:

- **About one batch in eight is a short one of 5 or 6 sets without an anchor.** When a new sample
  arrives just as a read begins, the buffer level crosses the watermark a second time and the
  sensor raises a second interrupt. The firmware recognises it as unusable for timing, as
  designed, but still reads the buffer. No data or timing is lost; it costs a few extra records.
- **A hand shake nearly reached the sensor's range limit.** Impacts on boots and boards will exceed
  it, as the research predicted.

A constant offset of a whole number of samples between anchor and sample cannot be ruled out from
one node's data. It would be the same on every node running this firmware, so it does not affect
aligning nodes with each other.

### Second node

A second node, built with the 100 µF capacitor across the card's supply, was flashed and checked
on USB (19 December 2026): crystal clock started, 32 GB card found, sensor reads 1.0 g at rest,
card usable as a drive with no card errors. It has not recorded on battery yet.

### Third node

A third node (`A36F9439C4E69ECD`) was flashed and checked on USB (20 December 2026): crystal clock
started, 16 GB card found, sensor reads 1.0 g at rest, supply 3.30 V, no card errors. It came with
factory firmware and needed the double reset press for its first upload. Its card was formatted
with the node (Master Boot Record, FAT32, 32 KB clusters) after a Disk Utility erase left a GUID
table; it then mounted after a replug, with 1.6 seconds of card reading. It has not recorded on
battery yet.

### Second test: controlled movements, stopped by switching off

Same node and day. Two recordings, of 6 and 54 seconds, both ended by cutting power. The longer one
followed a script: held still, turned onto one side, turned onto another, large slow movements,
then shaking.

| What | Result |
|---|---|
| Stopping by power cut | Both files decoded completely: no damaged record, no cut-off record at the end |
| Errors | 0 overruns, 0 card errors, 0 dropped sets, 0 sensor bus errors |
| Sample rate and jitter | 432.14 Hz; time-mark jitter 3 µs standard deviation, 15 µs worst |
| Script visible in the data | Three steady poses, then about 7 s of large movement, then 5 s of shaking up to 4.7 g and 400 degrees/s |
| Gyroscope against accelerometer | Between poses the gravity direction turned by 60, 124 and 65 degrees. Rotation integrated from the gyroscope predicted the new direction to within 2.3, 3.0 and 0.7 degrees |
| LED | Dark, then 2 s steady green, then short flashes, as designed at the time (recording is now shown in red) |

What this adds:

- **A recording survives being switched off.** Two out of two so far.
- **Gyroscope and accelerometer axes agree** in order, sign and scale. With two gyroscope axes
  swapped or the signs flipped, the same check is off by about 80 degrees.
- **The measured sample rate is the right time base.** Using the nominal 416 Hz instead made the
  third prediction worse: 4.5 degrees off, against 0.7.
- **The LED polarity is right.**

The node was hand-held in the "still" phases: gravity crept by about 3 degrees during the first
one. So the noise seen at rest (about 0.5 to 0.9 degrees/s and 6 to 11 mg) is not the sensor's own
noise, and the gyroscope's resting offset (about 2.3 degrees/s on one axis) is only roughly known.
A recording with the node lying on a table would give both.

## Not yet confirmed on hardware

| Assumption | Where | How to check |
|---|---|---|
| The battery divider is 1 MΩ over 510 kΩ | `config.h` | Compare the self-check's battery value with a multimeter |
| The 0.8 s sensor buffer is enough to ride out slow card writes | design | "overruns" stays 0 over hours, also in the cold |
| Which physical direction each of x, y and z is | sensor mounting | Lay the node on each face and note which axis reads 1 g |

## Known limits

- Cards must be FAT32, 32 GB or smaller, and formatted as described under "Formatting cards".
- macOS writes its own index files (`.Spotlight-V100`, `.fseventsd`) to the card when it mounts.
- No logging while on USB power.
- No radio: no live view, no remote start. Time alignment needs the shared movement described
  under "Aligning nodes in time".
- Battery life is not measured. The crystal oscillator and timer stay on to keep timestamps exact,
  which costs more power than a sleep-optimised design would.
- Up to 99 999 log files per card.
