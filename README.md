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
| Node firmware, step 1 (stand-alone logger) | Runs on one wired node. A first 70 s recording on battery decoded with no gaps or errors |
| Log file format and laptop decoder | Written; a round-trip test passes on a laptop |
| Time alignment across nodes | Tool written. Two real nodes aligned to within a few milliseconds in a 50-second test; drift over a long session not yet tested |
| Body reconstruction, animation | Not started. A 3D replay of each node's orientation exists, as a first look at the data |

What has been measured on hardware so far, and what is still open, is in
[docs/firmware.md](docs/firmware.md#first-recording-on-hardware).

## Layout

```
firmware/node_logger/   Arduino sketch for the Seeed XIAO nRF52840 Sense
tools/decode_log.py     reads a node's log file, prints a summary, writes CSV
tools/test_decode_log.py  round-trip test: firmware encoder -> file -> decoder
tools/align_logs.py     puts several nodes' recordings on one timeline
tools/test_align_logs.py  test of the alignment on simulated nodes
tools/orientation.py    each node's orientation over time (simple filter, for viewing)
tools/make_viewer.py    builds a 3D replay of aligned nodes (page in tools/viewer/)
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

With recordings from several nodes that were moved together, or knocked together, at the start and the end
(see [docs/firmware.md](docs/firmware.md#aligning-nodes-in-time)):

```bash
python3 tools/align_logs.py NODE1.GRL NODE2.GRL NODE3.GRL --csv-dir aligned/
```

To watch aligned nodes in 3D (`--still` takes a recording from the same node that has a still
moment, for its gyroscope's resting offset):

```bash
python3 tools/make_viewer.py NODE1.GRL NODE2.GRL --still NODE1_EARLIER.GRL --out viewer/
```

```bash
cd viewer && python3 -m http.server
```

Then open http://localhost:8000 in a browser.

To check the laptop tools (Python 3; the first test also needs a C++ compiler):

```bash
python3 tools/test_decode_log.py
```

```bash
python3 tools/test_align_logs.py
```
