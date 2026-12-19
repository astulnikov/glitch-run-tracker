# GlitchRun tracker

Small motion sensors ("nodes") worn on the body and mounted on skis or a snowboard. Each node
records how its body part moves during a run. Afterwards the recordings are combined with a GPS
track on a laptop to rebuild the rider's movement and path down the slope as a 3D animation.

This repository holds the node hardware design, the node firmware and the laptop tools.

## Status

| Part | State |
|---|---|
| Research and system design | Done, see [docs](docs/) |
| Node hardware, step 1 (ready-made modules, hand-wired) | Parts list and wiring defined; no node built yet |
| Node firmware, step 1 (stand-alone logger) | Runs on one wired node: self-check and USB drive tested. **Logging on battery not tested yet** |
| Log file format and laptop decoder | Written; a round-trip test passes on a laptop |
| Time alignment across nodes, body reconstruction, animation | Not started |

The firmware's known open points are listed in
[docs/firmware.md](docs/firmware.md#not-yet-confirmed-on-hardware). Read that list before the
first power-on.

## Layout

```
firmware/node_logger/   Arduino sketch for the Seeed XIAO nRF52840 Sense
tools/decode_log.py     reads a node's log file, prints a summary, writes CSV
tools/test_decode_log.py  round-trip test: firmware encoder -> file -> decoder
docs/                   design, hardware, firmware, research
```

## Documents

- [System overview](docs/system-overview.md): how the whole thing is meant to work.
- [Node hardware](docs/node-hardware.md): parts, wiring, assembly, sealing, where nodes go.
- [Firmware](docs/firmware.md): building, flashing, using a node, the log file format.
- [Roadmap](docs/roadmap.md): what comes next and in what order.
- [Research](docs/research.md): prior art and the reasons behind the design, with
  [sources](docs/research-sources.md).

## Quick start

1. Build one node: [docs/node-hardware.md](docs/node-hardware.md).
2. Flash it: [docs/firmware.md](docs/firmware.md#build-and-flash).
3. Record on battery, plug into USB, copy `LOGnnnnn.GRL` off the drive that appears.
4. Look at the recording:

   ```bash
   python3 tools/decode_log.py LOG00001.GRL --csv run.csv
   ```

To check the file format and decoder on a laptop (needs Python 3 and a C++ compiler):

```bash
python3 tools/test_decode_log.py
```
