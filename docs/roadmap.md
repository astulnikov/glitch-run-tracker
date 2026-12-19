# Roadmap

Ordered so that each step answers a question the next one depends on.

## 1. One node on the bench

- [x] Compile the firmware with the real board package.
- [x] Flash a XIAO, run the USB self-check.
- [x] Wire the card, record on battery, decode the file.
- [ ] Work through the table "Not yet confirmed on hardware" in [firmware.md](firmware.md).
- [ ] Measure current draw and estimate battery life.
- [ ] Leave a node logging in a freezer for an hour; check for overruns and write errors.

Done when: a one-hour recording decodes with no overruns, no dropped sets and a steady measured
sample rate.

## 2. Three nodes, clocks aligned

- [ ] Build two more nodes. (One more built and checked on USB.)
- [x] Write the tool that finds the shared shakes and puts all nodes on one timeline
      (`tools/align_logs.py`; two real nodes aligned to a few milliseconds in a short test).
- [ ] Check alignment by tapping all three nodes together mid-recording: the taps should line up
      to within a sample or two.

Done when: three recordings of one session share a timeline to within a few milliseconds.

## 3. First run on snow

- [ ] Skiing: both shins and pelvis. Snowboard: board, pelvis and chest.
- [ ] Phone GPS track of the same run, and video from behind for comparison.
- [ ] Compute orientation offline (VQF) and compare edge angle against the video.
- [ ] Look at how often the ±16 g range is exceeded on each node.

Done when: it is known whether orientation holds through carved turns, and whether the sensor
range and sample rate are right. These two answers decide the step-2 hardware.

## 4. First animation

- [ ] Standing and squat calibration to find how each node sits on its body part.
- [ ] Skis or board plus pelvis moving along the GPS track, rendered in Blender.

## 5. Full body

- [ ] Seven nodes: shins, thighs, pelvis, chest, helmet.
- [ ] Skeleton fit (OpenSim OpenSense or SlimeVR Server's model), export to BVH or glTF.
- [ ] Terrain surface from elevation data or from the track.

## 6. Better hardware

- [ ] Custom board: 32 g sensor, soldered flash, sealed case.
- [ ] Firmware on Zephyr with a radio time beacon from a master node.
- [ ] Dual-band GPS logger on the helmet, post-processed for decimetre accuracy.

## Later

- Phone app integration: start and stop, time marks, download over Bluetooth through the master
  node.
- Barometer for jump height.
- Arms (eleven nodes).
