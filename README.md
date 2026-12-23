<p align="center">
  <img src="docs/images/banner.png" alt="Drive-Rig: constraint-based vehicle rigs for Blender" width="100%">
</p>

<p align="center">
  <img alt="Blender 4.2+" src="https://img.shields.io/badge/Blender-4.2%2B-orange?logo=blender&logoColor=white">
  <img alt="Version 1.5.0" src="https://img.shields.io/badge/version-1.5.0-brightgreen">
  <img alt="License GPL-3.0-or-later" src="https://img.shields.io/badge/license-GPL--3.0--or--later-blue">
  <img alt="Free and open source" src="https://img.shields.io/badge/price-free-success">
</p>

<p align="center">
  <a href="#install">Install</a> &nbsp;·&nbsp;
  <a href="#quick-start">Quick start</a> &nbsp;·&nbsp;
  <a href="#features">Features</a> &nbsp;·&nbsp;
  <a href="#animate-it">Animate</a> &nbsp;·&nbsp;
  <a href="docs/MANUAL.md">Full manual</a> &nbsp;·&nbsp;
  <a href="https://extensions.blender.org/author/6549/">Leave a review</a>
</p>

# Drive-Rig

**Fast, constraint-based rigs for cars and other four-wheeled vehicles in Blender.**
Pick your body and four wheels, press one button, and get a rig with bright controllers, suspension, steering
(front and rear), brakes, body dynamics, path following and keyboard driving.

Free and open source. Built only from standard Blender bones, constraints and drivers, so a finished rig keeps
working in files where Drive-Rig is **not** installed.

<p align="center">
  <img src="docs/images/features.png" alt="Drive-Rig features: controllers, suspension, steering, brakes, Follow Path and WASD driving" width="100%">
</p>

## Features

- **One-click rig** from your body, four wheels and (optionally) brakes and a ground mesh
- **Bright, colour-coded controllers** that sit outside the car, so they are never drawn through the body
- **Wheel spin** from distance travelled, with the wheel radius measured automatically from your meshes
- **Steering with Ackermann geometry**, from a slider or a steering-wheel controller above the car
- **Rear-wheel steering** with an on/off switch (off by default): counter-phase for tight turns, in-phase for stability
- **Brakes** that steer with the wheel and ride the suspension, but do not spin
- **Independent suspension** with travel limits, and body pitch and roll from the ground
- **Body dynamics and spring response**: brake dive, acceleration squat, cornering roll, bounce over bumps
- **Follow Path**: drive a curve with automatic steering, or drag the **Position on Path** bar
- **Drive with WASD**: drive in the viewport and record the drive as animation
- **Side checks**: warns you in red when a wheel or brake is on the wrong side, or the direction is wrong
- Works with four forward directions (-Y, +Y, -X, +X)

## Install

Requires **Blender 4.2 or newer**.

**From the Blender Extensions platform**
Open *Edit > Preferences > Get Extensions*, search for **Drive-Rig** and press **Install**.

**From a downloaded zip**
1. Download `drive_rig-1.5.0.zip` from the [Releases](../../releases) page.
2. In Blender: *Edit > Preferences > Get Extensions*, open the **v** menu (top right) and choose
   **Install from Disk...**, then pick the zip.
3. Open the 3D Viewport sidebar (**N**) and find the **Drive-Rig** tab.

## Quick start

<p align="center">
  <img src="docs/images/workflow.png" alt="Three steps: pick the parts, build Drive-Rig, animate" width="100%">
</p>

1. Model your vehicle with **separate wheel objects**: one mesh per wheel (join tyre and rim into one object).
   Wheels should be upright and roughly round; their origins can be anywhere.
2. In the **Setup** panel assign:
   - the **Body** object (and optionally a collection of extra parts such as doors or lights)
   - the **Direction** your vehicle faces (Blender's Front view looks at a `-Y` car). Do this before the wheels,
     because the panel uses it to check the wheel sides
   - the four **wheels**, in the grid that matches the car seen from above (Left | Right, Front / Rear).
     Left and Right are as seen from the driver's seat, looking forward
   - optionally the four **brakes**, rear-wheel steering, and a **Ground** mesh
3. Click **Build Drive-Rig**.
4. Enter **Pose mode** and use the controllers. Wheels spin when you move the blue **Root** outline along its own **Y** axis.
   Steer with the **Steering** slider or by turning the yellow steering wheel above the car.

<p align="center">
  <img src="docs/images/ui.png" alt="Illustration of the Setup panel and the Animation tab" width="100%"><br>
  <sub>Illustration of the Drive-Rig panels in Blender's sidebar.</sub>
</p>

## Controllers

Every controller is a thick, bright outline in its own colour, outside the body, sized automatically from your
wheels and body.

<p align="center">
  <img src="docs/images/controllers.png" alt="The colour-coded controllers seen from above and from the side" width="100%">
</p>

| Controller | Colour | What it does |
| --- | --- | --- |
| **Root** | Blue | Move and rotate the whole vehicle |
| **SteerCtrl** | Yellow | A steering wheel above the roof: turn it to steer |
| **Wheel arrows** | Green | Show each wheel and its spin |
| **Springs** | Yellow | Stretch and compress with the suspension |
| **Ground brackets** | Orange | Show where each wheel touches the ground |
| **Body** | Green | Rotate it to lean the body by hand |

## Animate it

Open the **Animation** tab and choose **WASD** or **Follow Path** with the switch at the top.

<p align="center">
  <img src="docs/images/animation.png" alt="WASD driving and Follow Path with the Position on Path value bar" width="100%">
</p>

### Drive with WASD

Press **Drive with WASD** and the vehicle answers the keyboard. With *Record Animation* on, the drive becomes keyframes.

| Key | Action |
| --- | --- |
| **W** / Up | Gas |
| **S** / Down | Brake, and when stopped, reverse |
| **A** / Left, **D** / Right | Steer |
| **Space** | Handbrake |
| **Shift** | Boost |
| **Esc** / Enter | Finish and keep the result |
| **Right-click** | Discard the drive |

### Follow Path

Pick a curve and press **Follow Path**: the vehicle drives it with automatic steering, wheel spin and (optionally) body dynamics.

- **Position on Path** value bar: drag it and the vehicle moves along the curve, live. At `0` it is back at the start.
  Press **Key Position** to key it at the current frame.
- **Start Offset**, **Side Offset**, **Reverse Direction**, **Laps** (closed curves), **Follow Curve** and **Follow Path Height**
- **Fixed Position** mode for parking cars along a road

## How it works

<details>
<summary><b>Rig anatomy</b> (the bones Drive-Rig creates)</summary>

| Bone | Purpose |
| --- | --- |
| `Root` | Master control (blue outline). Holds the steering, suspension, dynamics and `travel` properties |
| `SteerCtrl` | Steering wheel icon above the roof. Its vertical rotation adds to `steering` |
| `Ground_FL/FR/RL/RR` | Contact bones projected straight down onto the ground mesh (orange brackets) |
| `BodyBase` | Hidden body solver: rides at the average contact height and pitches and rolls with the ground |
| `Body` | Child of `BodyBase` (green double arrow). Body parts are parented here |
| `Susp_FL/FR/RL/RR` | Hidden, keep each wheel on the ground within the travel limits |
| `Coil_FL/FR/RL/RR` | Spring graphics (yellow) that stretch with the suspension |
| `Steer_FL/FR/RL/RR` | Hidden steering pivots. Brakes are parented here |
| `Wheel_FL/FR/RL/RR` | Wheel spin, driven by `travel` and the wheel radius |

</details>

The full manual covers steering geometry, baking, body dynamics, suspension settings and troubleshooting:
**[docs/MANUAL.md](docs/MANUAL.md)**.

## Current limitations

- Four wheels only (cars, small trucks, buggies...)
- Dynamics and springs need a bake: they are a filtered response to your Root animation, not a full physics simulation
- WASD driving uses a simple, forgiving car model (no skidding or drifting)
- Follow Path uses the first spline of the curve

**Roadmap:** more axles for trucks and buses, tracked vehicles, drift and skidding, light and follow-camera helpers,
more controller styles.

## Support and contact

- Questions, ideas or bug reports: [open an issue](../../issues)
- Facebook: [facebook.com/sanjaya3d](https://facebook.com/sanjaya3d)
- If Drive-Rig helps you, **[a review on the Blender Extensions site](https://extensions.blender.org/author/6549/)** helps a lot

## License

GPL-3.0-or-later. See [LICENSE](LICENSE). Copyright (C) 2026 Sanjaya3D.
