# System overview

The goal is a 3D replay of a ski or snowboard run: a figure that moves as the rider moved,
travelling along the path the rider took.

A research group has done this on snow with 7 sensors and a precise GPS receiver, reaching joint
positions within 6 to 17 cm and body-segment angles within a few degrees (Fasel et al. 2016, see
[research](research.md)). This project follows that approach with inexpensive parts.

## The pieces

```
 nodes on body and board        phone or GPS logger
 (motion, 416 samples/s)        (position, 1-25 fixes/s)
          |                              |
          |  log files on microSD        |  track file
          v                              v
        +----------------------------------+
        |  laptop: align clocks, compute   |
        |  orientation, fit a skeleton,    |
        |  place it on the track           |
        +----------------------------------+
                         |
                         v
              animation (BVH / glTF) -> Blender
```

- **Nodes** only record. They do not talk to each other or to a phone while riding. This keeps
  them simple and means nothing is lost when a radio link drops.
- **Position** comes from GPS: the phone at first, a dedicated dual-band receiver on the helmet
  later for decimetre accuracy.
- **All processing happens afterwards on a laptop.** Files are large (about 20 MB per node per
  hour) and that is fine.

## What a node measures

Each node has one sensor chip that measures two things, 416 times a second:

| Measurement | What it tells us |
|---|---|
| Rotation rate (gyroscope), 3 axes | How the body part is turning; integrated, it gives orientation |
| Acceleration, 3 axes | Which way is down (gravity), plus turn forces, impacts and vibration |

It also logs its own temperature and battery voltage.

A node does **not** measure where it is. Positions of body parts are computed from a skeleton:
known bone lengths plus the orientation of each segment give the position of every joint.

There is no compass in the nodes. Steel edges and bindings disturb a compass too much.

## Where nodes go

| Set | Nodes | What it gives |
|---|---|---|
| First test, skiing | both shins, pelvis | Edge angle, turn timing, clock alignment test. Legs between are guessed |
| First test, snowboard | board by the front binding, pelvis, chest | Board angle and rotation, upper-body lean |
| Body | both shins, both thighs, pelvis, chest, helmet (7) | A full lower body and trunk, as in the reference study |
| Body with arms | the 7 plus upper arms and forearms (11) | Arms in the animation |

Details on placement are in [node-hardware.md](node-hardware.md#where-to-mount).

## How the data is interpreted

1. **One clock for all nodes.** Every node timestamps samples with its own crystal clock, which is
   never adjusted. Before and after a session all nodes are moved together as one bundle; that
   shared movement is found in every recording and gives each node's offset and drift. Later
   versions add a radio time beacon instead.
2. **Orientation of each node.** A fusion filter (VQF, run offline) integrates the gyroscope and
   uses gravity to stop tilt from drifting. In a carved turn the accelerometer feels the turn force
   as well as gravity, so the acceleration known from GPS is subtracted first.
3. **Heading.** Without a compass, heading comes from the direction of travel and from the knee
   behaving like a hinge, which ties neighbouring segments together.
4. **Node to body.** A few seconds standing still and a few squats at the start tell the software
   how each node sits on its body part.
5. **Skeleton.** Segment orientations drive a skeleton with the rider's bone lengths.
6. **Path.** GPS fixes are smoothed together with the pelvis node's data, which fills in the shape
   of each turn between fixes.
7. **Animation.** The skeleton moving along the path is exported as BVH or glTF and rendered in
   Blender, on a surface built from elevation data or from the track itself.

## What is still unproven

- **Orientation in long carved turns.** Nobody has published how large the error is with cheap
  sensors on snow. The first three-node test, filmed, answers this.
- **Relative heading between segments** over a run of several minutes without a compass.
- **Sensor range on skis and boards.** The first node's sensor measures up to 16 g. Vibration on
  boots and boards may exceed that; shins and the body are gentler.
- **Feet on the snow.** Small errors can make skis appear to float or sink. Pinning them to the
  terrain surface is a rendering fix.
- **Phone GPS accuracy on a rider.** A few metres is expected, which is enough for a first movie.
