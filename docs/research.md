# Research summary

What was found before any hardware was chosen, and the design decisions that follow from it.
Sources, prices and the full tables are in [research-sources.md](research-sources.md). Where a
statement below is our own inference and not a published result, it says so.

## Can it be done?

Yes, with known limits.

- **Fasel et al. 2016** reconstructed alpine skiers on snow with 7 inertial sensors at 500 Hz
  (shins, thighs, lower back, chest, helmet) and a differential GPS receiver on the helmet. Joint
  positions were within 6 to 17 cm, segment orientation accurate to about 2 degrees. They used no
  compass and took heading from the direction of travel. This is the template for the project.
- **Fasel et al. 2017** did it with 11 sensors and no GPS, against a camera system indoors: joint
  centres within 11 cm.
- **Ruiz-Garcia et al. 2021** measured ski orientation with one sensor per ski: errors of 1.5 to
  3.4 degrees on a simulator.
- **Groh et al. 2016** detected and classified snowboard tricks from one sensor behind the front
  binding with 90 to 93 % success.
- **Yu et al. 2016** found the pelvis to be the best single place for detecting turns.

No published measurement was found of how well cheap consumer sensors and free fusion software
hold orientation through real carved turns. That is the main thing the first test must answer.

## Decisions and their reasons

### Nodes record locally; nothing is streamed

- A phone can hold only a handful of Bluetooth connections, the limit is unpublished on iOS, and
  typical iPhone throughput is around 0.1 Mbit/s. Seven to eleven nodes streaming 400 samples a
  second do not fit.
- A body between two radios weakens the signal (general knowledge, not sourced here). A dropped
  link during a run would leave holes.
- Recording locally needs no radio at all for the first version, and loses nothing.

### No compass

Research on body-worn sensors finds magnetic disturbance worst at the feet, and ski edges and
bindings are steel. The reference study worked without one.

### Sample at around 400 to 500 Hz

The reference study used 500 Hz. Vibration measured on ski boots has most of its power between
1.5 and 35 Hz (Supej et al. 2018), so the rate is generous for body movement and leaves room to
study impacts. The first sensor's nearest setting is 416 Hz.

### ±16 g is enough to start, probably not for skis and boards

From the same vibration study we infer band-limited peaks of roughly 10 to 13 g on boots. That is
close to the 16 g limit of the first sensor. Shins, thighs and trunk are gentler. The step-2 board
uses a sensor with a 32 g range for boots, skis and boards.

### Position from GPS, improved in steps

- Stand-alone GPS on a skier is good to about 2 to 12 m; only differential dual-frequency reaches
  under a decimetre (Gilgien et al. 2014).
- A phone track is enough for a first movie. A dual-band receiver on the helmet with
  post-processing (RTKLIB) is the upgrade.
- Ultra-wideband ranging between nodes was considered and set aside: a torso in the path raised
  the median error from 4 cm to 32 cm in one study.

### Process on a laptop with existing open software

| Task | Software | Licence |
|---|---|---|
| Orientation from gyro and accelerometer | VQF (offline variant) | MIT |
| Skeleton fit from orientations | OpenSim OpenSense, or SlimeVR Server's skeleton model | Apache-2.0; MIT / Apache-2.0 |
| GPS post-processing | RTKLIB | BSD-2-Clause |
| Combining GPS and inertial data | GTSAM | BSD |
| Animation and rendering | Blender, via BVH or glTF | |

Learned pose models (DIP, TransPose, PIP and others) depend on body models and data sets licensed
for non-commercial use only, so they are for comparison at most.

**Our inference, not a published result:** in a carve lasting several seconds, a filter that
trusts the accelerometer for "down" will be pulled toward the lean. The plan is to subtract the
acceleration known from GPS before fusion.

### Arduino first, Zephyr second

- Arduino gets a logging node working in days: ready libraries for the card and USB drive mode.
- The later radio time beacon needs Nordic's proprietary radio with exact timestamps, which
  Nordic's own SDK (nRF Connect SDK, built on Zephyr) supports and Arduino does not.
- **SlimeVR's nRF tracker firmware** (MIT / Apache-2.0) is built on that SDK and already has
  drivers for the step-2 sensor and a working radio link. It streams and does not log, so storage
  would be added.
- The log file format stays the same across both, so the first firmware is cheap to replace.

### Clocks are aligned afterwards, never adjusted while recording

Crystals differ from part to part and drift with temperature, by tens of parts per million. Two
nodes, one at −10 °C outside and one at +30 °C under a jacket, can drift apart by something like a
tenth of a second per hour (our estimate; not measured). Each node therefore keeps a
free-running clock and the offset and drift are solved on the laptop, from a shared shake at the
start and end, and later from radio beacons.

## Existing products

- **Carv 2**: one clip per boot with accelerometer and gyroscope, sold as a coaching subscription.
  The closest commercial product, and it shows that two or three nodes already give useful data.
- **Sony mocopi**: six sensors and a learned model, for avatars, not sport.
- **Xsens, Rokoko**: wired or radio suits with 17 or more sensors; professional prices.
- **SlimeVR**: open full-body trackers for virtual reality; streaming only, but much reusable code.

## If this were ever sold

Not a goal now, noted so nothing is designed into a corner:

- Building up to five devices for personal use is exempt from US radio certification.
- A sold device needs radio testing even with a certified module, and Bluetooth qualification
  costs $12,000 for a basic member. EU rules were not checked.
- A phone app talking to nodes needs Bluetooth permissions and background modes on both platforms.

## Not verified

Exact Bluetooth connection limits on phones; sensor bias over temperature; magnetic error near ski
hardware; phone GPS accuracy on a skier after post-processing; several datasheet figures for the
step-2 sensor (the vendor's pages could not be opened). The full list is at the end of
[research-sources.md](research-sources.md).
