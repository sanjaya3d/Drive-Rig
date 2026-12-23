# Drive-Rig

Fast, constraint-based rigs for cars and other four-wheeled vehicles in Blender, with colourful
controllers, suspension, steering (front and rear), brakes, body dynamics, spring response, path
following and keyboard driving.

Free and open source (GPL-3.0-or-later).

**Contact:** [facebook.com/sanjaya3d](https://facebook.com/sanjaya3d) |
**Review:** [Drive-Rig on the Blender extensions site](https://extensions.blender.org/author/6549/)

The rig is built only from standard Blender features - bones, constraints, drivers and custom
properties - so a finished rig keeps working in files where Drive-Rig is **not** installed.

## Features

- One-click rig from your body, four wheels and (optionally) brakes and a ground mesh
- **Bright, colour-coded controllers** that sit outside the car, so they are not drawn through the body
- Wheel radius measured automatically from the wheel meshes
- **Wheel spin** from distance travelled: live for straight lines, bakeable for any path
- **Steering** with Ackermann geometry (the inner wheel turns more), driven by a slider or a steering-wheel
  controller above the car
- **Rear-wheel steering** with an on/off switch (off by default, for vehicles that have it): counter-phase for tight
  turns or in-phase for stability, with correct geometry
- **Brakes**: calipers that steer with the wheel and move with the suspension, but do not spin
- **Follow Path**: drive the vehicle along a curve, with automatic steering worked out from the path
- **Drive with WASD**: drive the vehicle in the viewport with the keyboard, and record the drive as animation
- **Ground detection**: every wheel is shrinkwrapped onto your ground mesh
- **Independent suspension** with travel limits, and **body pitch and roll** from the ground
- **Body dynamics**: brake dive, acceleration squat and cornering roll
- **Spring response**: the body lags, overshoots and bounces over bumps, kerbs, braking and cornering
- Works with any of four forward directions (-Y, +Y, -X, +X), and warns you when the wheels do not
  match the chosen direction

## Install

Requires **Blender 4.2 or newer**.

1. Download `drive_rig-1.5.0.zip`.
2. In Blender: *Edit > Preferences > Get Extensions*, open the **v** menu (top right) and choose
   **Install from Disk...**, then pick the zip.
3. Open the 3D Viewport sidebar (**N**) and find the **Drive-Rig** tab.

If you tried one of the early test builds (it was called *Open Vehicle Rig*), remove it first under
*Preferences > Get Extensions > Installed* so you do not get two panels.

## Quick start

1. Model your vehicle with **separate wheel objects**: one mesh per wheel (join tyre and rim into
   one object, or parent extras to the wheel). Wheels should be upright and roughly round; their
   origins can be anywhere because the add-on measures the mesh itself.
2. In the **Setup** panel assign:
   - the **Body** object (and optionally a collection of extra parts such as doors or lights)
   - the **Direction** your vehicle faces (Blender's Front view looks at a `-Y` car). Do this before the wheels, because
     the panel uses it to check the wheel sides
   - the four **wheels**, in the grid that matches the car seen from above (Left | Right, Front / Rear).
     Left and Right are as seen from the driver's seat, looking forward. The panel warns you in red if a
     tyre looks like it is on the wrong side
   - optionally the four **brakes** (calipers), each on the same side as its wheel
   - optionally **Rear-Wheel Steering** (a switch, off by default) and a **Ground** mesh
3. Click **Build Drive-Rig**.
4. Enter **Pose mode** and use the controllers (see below). Wheels spin when you move the blue **Root**
   outline along its own **Y** axis. Steer with the **Steering** slider or by turning the yellow
   steering wheel above the car.

Rigs built with earlier versions keep working, but they lack the newer features.

**Changed something in Setup, or want the newer features?** Fix it in Setup, then open **Rig Controls > Manage** and press
**Update Rig**. It rebuilds the rig from the current Setup settings (after asking you to confirm), and keeps the suspension
and dynamics tuning you made on the rig. Animation on the old rig is lost, and **Ctrl+Z** brings the old rig back. If the
Body or a wheel is still missing in Setup, Update Rig refuses to start, so it never removes a rig it cannot replace.

The panels in the **Drive-Rig** tab:

| Panel | What it has |
| --- | --- |
| Setup | Assign body, direction, wheels, brakes, ground and rear steering, then build |
| Rig Controls | Steering, max steering angle, Ackermann, rear-wheel steering, and these sections: |
| - Ground & Suspension | Ground follow, ground object, body follow, max tilt, suspension travel |
| - Body Dynamics | Dive/squat and roll strength, baked acceleration and spring values |
| - Wheels | Wheel radius per wheel |
| - Motion & Bake | Bake settings and the Bake Motion / Clear Bake buttons |
| - Manage | X-ray toggle, show / hide mechanical bones, **Update Rig** and **Remove Rig** (both red) |
| **Animation** | Its own tab: a **WASD \| Follow Path** switch. **WASD** drives the vehicle with the keyboard, live or recorded. **Follow Path** drives it along a curve or places it on one |
| About | Version and contact links |

The **Animation** tab appears next to Rig Controls whenever a Drive-Rig is active. The switch at its top remembers your
choice.

## Controllers

Every controller is drawn as a thick, bright outline in its own colour, and sits **outside the body** (on
the ground around the car, above the roof, and on the outer side of each wheel). They are sized
automatically from your wheels and body.

| Controller | Colour | Looks like | What it does |
| --- | --- | --- | --- |
| **Root** | Blue | Rounded outline on the ground around the car, with arrows front and rear and two curved turn arrows | Move and rotate the whole vehicle |
| **SteerCtrl** | Yellow | A steering wheel floating above the roof, with turn arrows | Turn it to steer. It adds to the *Steering* slider and stops at *Max Steering* |
| **Wheel arrows** | Green | Ring with two circular arrows on the outer side of each wheel | Shows the wheel and its spin |
| **Springs** | Yellow | A coil spring on the outer side of each wheel | Stretches and compresses with the suspension |
| **Ground brackets** | Orange | A footprint under each wheel with an L-shaped leader | Shows where each wheel touches the ground |
| **Body** | Green | A double arrow on the ground beside the car | Rotate it to lean the body by hand |

Notes:

- **Not see-through:** by default the controllers are hidden where the car is in front of them, as they
  would be on a solid object. If you prefer to see them through the car, turn on **Manage > X-Ray
  Controllers**.
- The steering wheel only turns about the vertical axis (positive turns left); its other channels are
  locked. You can keyframe it, use the slider, or both.
- The wheel arrows, springs and brackets follow the rig and are locked, so you cannot move them by accident.
- **Mechanical bones** (`BodyBase`, `Susp_*`, `Steer_*`) do the work behind the scenes. They are hidden so only
  the controllers remain. Use **Manage > Show Mechanical Bones** to see them while debugging.
- If you cannot see the controllers, check that you are in **Pose mode** and that *Overlays > Bones* is on.
- The controller shapes are ordinary mesh objects in a hidden collection called `DriveRig_Shapes`, so they are
  saved with your file and the rig works without Drive-Rig installed. To use your own shape for a bone, open
  *Bone properties > Viewport Display > Custom Shape* and pick any object. *Remove Rig* deletes the rig's shapes too.
- Line thickness comes from *Bone properties > Viewport Display > Custom Shape > Wire Width*.

## Brakes

Assign the brake objects (usually the calipers) in **Setup > Brakes (optional)**. Any of the four can be left
empty. Each brake:

- **steers** with its wheel (front and rear steering)
- **moves with the suspension**
- does **not spin** with the wheel

Put the brake *disc* in the wheel object if it should spin with the tyre. If a brake is made of several
parts, parent the extra parts to the main brake object. Brakes must be separate objects from the wheels.

## Steering, rear-wheel steering and the Ackermann angle

The steering angle comes from the **Steering** slider (-1 to +1, positive turns left) plus the rotation of the
yellow steering wheel, limited to **Max Steering**.

**Rear-Wheel Steering** is a switch, and it is **off by default**, because most vehicles do not steer with their rear
wheels. Turn it on in **Setup** (or later with the toggle in **Rig Controls**) only for a vehicle that does. While it is
off the rear wheels always stay straight, whatever the amount is set to. While it is on, **Amount** sets how much the
rear wheels steer, as a fraction of the front angle:

| Amount | Effect |
| --- | --- |
| `0` | Rear wheels stay straight |
| Negative, e.g. `-0.5` | Rear wheels steer the **opposite** way: a tighter turn at low speed |
| Positive, e.g. `+0.5` | Rear wheels steer the **same** way: stable lane changes at speed |

The switch applies everywhere: the steering, Auto Steer on a path, and WASD driving. Rigs built before the switch
existed keep working: they have no switch and always use the amount.

All four wheels are placed so their axes meet at one turn centre, so nothing scrubs sideways. *Ackermann* (0 to
1) blends from parallel wheels to this correct geometry.

## Follow Path

Draw a curve (*Add > Curve > Bezier*, or any curve), open the **Animation** tab, switch to **Follow Path**, pick the curve and
press **Follow Path**. The vehicle is placed at the start of the curve, facing along it, and drives to the end.
Wheel spin, steering and the body motion are baked for you.

| Setting | What it does |
| --- | --- |
| *Path* | The curve to follow (the first spline is used) |
| *Use Scene Frame Range* | Drive from the scene's start to its end frame, or untick to give your own *Start* and *End* |
| *Speed* | *Ease In and Out* (starts and stops smoothly), *Constant*, *Ease In*, or *Ease Out* |
| *Start Offset* | Set off this far along the path (a distance from its start) instead of from the very start. The vehicle then drives from there to the end. On a closed curve it sets off from that point and finishes back there |
| *Reverse Direction* | Drive the curve backwards |
| *Laps* | How many times to drive round a closed curve |
| *Side Offset* | Drive this far to the right of the curve (negative = left) |
| *Follow Curve* | On (default): the vehicle turns to face along the path. Off: it keeps the direction it already has while it travels along the path |
| *Follow Path Height* | Also follow the curve's ups and downs. Off keeps the car at ground level and lets the ground mesh handle hills |
| *Auto Steer* | Work out the steering from the bends of the path and keyframe it |

### The Position on Path value bar

Right under the path picker there is a **Position on Path** bar from `0` to `1`. **Drag it and the vehicle moves along the
curve, live**: raise the value and the vehicle goes forward along the path, and at `0` it goes back to the **start of the
path**. On a closed curve `1` wraps back round to the start. Dragging only moves the vehicle, it does not change your
animation. Use it to place or preview the vehicle anywhere on the path.

### Fixed Position

These options work like the Offset and Fixed Position of Blender's Follow Path constraint. Turn on **Fixed Position**
to place the vehicle at one spot on the path instead of driving it. The panel then shows:

| Setting | What it does |
| --- | --- |
| *Reverse Direction*, *Side Offset*, *Follow Curve*, *Follow Path Height* | As above. While Fixed Position is on, changing them moves the vehicle to match |
| **Key Position** | Keys the vehicle at the bar's position at the **current frame**, so it stays there |

Move the bar to the spot you want, then press **Key Position**. This is handy for parking cars along a road, and for animating
the vehicle by hand: key a position at one frame, move the bar, go to another frame and key again. If the Root already has
other animation, the pose follows that animation on other frames.

How it works and what to know:

- Follow Path writes **keyframes on the Root bone**, one per frame, so you can still edit them afterwards (in the
  Graph Editor or Dope Sheet). It replaces the Root's location and rotation keys on those frames.
- **Auto Steer** estimates the steering from how the path turns, and takes the *Rear-Wheel Steering* amount (when the switch is on) into
  account (with counter-phase rear steering the front wheels need less angle). Raise *Steering Smoothing* in
  Motion & Bake if the steering looks twitchy.
- Bezier and Poly curves are followed exactly. A NURBS curve is followed along its control points, so convert it
  to Bezier for an exact path.
- Move the path or change the settings and press **Follow Path** again to redo it.
- The *Rear-Wheel Steering* switch and amount are read when the steering is baked. If you change it afterwards, run Follow Path (or
  Bake Motion) again.

## Drive with WASD

Open the **Animation** tab, make sure **WASD** is chosen, and press **Drive with WASD**. The vehicle now answers the keyboard:

| Key | Action |
| --- | --- |
| **W** or Up | Gas |
| **S** or Down | Brake, and when stopped, reverse |
| **A** or Left | Steer left |
| **D** or Right | Steer right |
| **Space** | Handbrake |
| **Shift** | Boost |
| **Esc** or Enter | Finish and keep the result |
| **Right-click** | Discard the drive |

The status bar shows the speed. The mouse still works, so you can orbit (middle mouse), zoom and pan the view
while you drive. The wheels steer and spin, the suspension follows the ground, and the body leans, dives and
squats as you drive. Rear steering and the Ackermann angle apply too.

| Setting | What it does |
| --- | --- |
| *Record Animation* | On: the drive is recorded as keyframes (see below). Off: free driving that does not change the animation |
| *Top Speed* | Highest forward speed in km/h (Shift boosts it). Reverse is slower |
| *Acceleration* | How quickly the vehicle gains speed (m/s squared) |
| *Braking* | How hard S brakes (m/s squared) |
| *Grip* | Highest sideways acceleration (m/s squared). At speed the steering angle is reduced so the vehicle stays within this, as a real car's would |
| *Steering Response* | How quickly the steering follows A and D |

**Record Animation.** The scene plays as you drive, one frame per step at the scene's frame rate, starting from
the current frame. The Root bone's location and rotation and the steering are keyframed. When you finish,
Drive-Rig bakes the wheel spin (and the body dynamics and spring response, as set in Motion & Bake) for the
recorded frames, so the result is ordinary animation that you can edit and play back. Other animation in the
scene (a camera move, for example) plays along while you drive.

- Recording replaces the Root's location, rotation and steering keys on the frames you drive. **Ctrl+Z** undoes the
  whole drive after you finish.
- Right-click while driving throws the take away and puts the vehicle back where it started.
- To start from a certain place, move the Root there first and set the frame where the take should begin.

**Free driving** (Record Animation off) lets you drive around freely. The vehicle stays where you stop, nothing is
keyframed, and right-click puts it back where it was.

Speeds assume **1 Blender unit = 1 metre** (the scene's unit scale is taken into account).

## Baking motion: curves, reversing and body dynamics

The live wheel rotation reads the Root bone's local Y location, which is exact for straight-line motion only. For
turns, reversing, Follow Path, animation on the armature object itself, or body dynamics, set your frame range and
press **Bake Motion** (Follow Path does this for you). It samples the real path and keyframes properties on the
Root bone:

| Property | Baked when | What it is |
| --- | --- | --- |
| `travel` | always | Distance driven, so the wheels spin correctly on any path |
| `steering` | *Also Bake Steering* (or Follow Path's *Auto Steer*) | Estimated from how the Root bone turns |
| `accel_long`, `accel_lat` | *Bake Body Dynamics* | Acceleration along and across the vehicle, in g |
| `spring_pitch`, `spring_roll`, `spring_heave` | *Bake Spring Response* | Offsets that make the body lag, overshoot and bounce |

**Clear Bake** deletes those keys, puts the values back to zero and restores the live behaviour.
Re-bake whenever you change the Root animation, the ground or the scene frame rate.

### Body dynamics

The baked accelerations tilt the body on top of the terrain tilt:

| Situation | Result |
| --- | --- |
| Braking | Nose dives |
| Accelerating | Rear squats, nose lifts |
| Turning left | Body leans right (outside the turn); the outside wheels compress and the inside wheels extend automatically |

`pitch_gain` (degrees of pitch per g, default 4) and `roll_gain` (degrees of roll per g, default 6) set how strong it
is; 0 switches an effect off. Real cars sit around 1-3 degrees per g, so the defaults are slightly exaggerated for
animation. `max_tilt` limits the total. These stay live after baking.

- Dynamics follow your animation, so smooth motion gives smooth tilt. Linear keyframes create sudden acceleration
  spikes at each key; raise *Dynamics Smoothing* or use eased keyframes.
- Accelerations assume **1 Blender unit = 1 metre** (the scene's unit scale is taken into account). If your scene
  uses another scale, adjust the gains instead.

### Spring response

With **Bake Spring Response** ticked, the body motion is run through a spring-damper, the way a real suspension
behaves:

- drive onto a kerb and the body lags behind, then overshoots and settles
- brake hard and the nose dives, rebounds slightly, and settles
- take a corner and the body rolls over, rocks a little, and settles

It applies to the dive, squat and roll **and** to the terrain: pitch, roll and the body's height over bumps, hills
and kerbs (the bounce). The wheels stay on the ground and the suspension travel absorbs the difference, within the
`susp_up` / `susp_down` limits.

| Setting | What it does |
| --- | --- |
| *Spring Frequency* | How quickly the body oscillates, in Hz. Real cars ride at about 1-2 Hz. Higher = stiffer and quicker |
| *Spring Damping* | `0.2` very bouncy, `0.5` lively settle (default), `1.0` no overshoot at all |

On level ground at constant speed the spring offsets are zero. The spring settings take effect when you bake;
`body_follow`, the gains and `max_tilt` still work live afterwards.

## Suspension settings

| Property | What it does |
| --- | --- |
| `ground_follow` | How strongly the wheels snap to the ground object (0 = ignore the ground) |
| `body_follow` | `1` = the body tilts fully with the ground and the wheels barely move relative to it. Lower values keep the body flatter and let the wheels travel more |
| `max_tilt` | Largest pitch or roll the body may take, in degrees |
| `susp_up` / `susp_down` | How far a wheel may move up (compression) or down (droop) relative to the body. A wheel that reaches `susp_down` hangs in the air |

Defaults are based on the wheel radius.

## Rig anatomy

| Bone | Purpose |
| --- | --- |
| `Root` | Master control (blue outline). Holds `steering`, `max_steer`, `ackermann`, `rear_steer_on`, `rear_steer`, `rear_ratio` (driven: the amount while the switch is on, else 0), `ground_follow`, `body_follow`, `max_tilt`, `susp_up`, `susp_down`, `pitch_gain`, `roll_gain`, `accel_long`, `accel_lat`, `spring_pitch`, `spring_roll`, `spring_heave`, `travel` |
| `SteerCtrl` | Steering wheel icon above the roof (yellow). Its vertical rotation adds to `steering` |
| `Ground_FL/FR/RL/RR` | Vertical contact bones (head on the ground, tail at the wheel centre), projected straight down onto the ground mesh. Shown as orange brackets |
| `BodyBase` | Body solver (hidden): rides at the average contact height and pitches/rolls with the ground plane plus the baked dynamics and spring offsets |
| `Body` | Child of `BodyBase`, shown as the green double arrow. Body parts are parented here. Adds the sprung bounce (`spring_heave`) |
| `Susp_FL/FR/RL/RR` | Hidden, just outboard of each wheel, children of `Body`. Slide along the body's local Z to keep the wheel on the ground, within the travel limits |
| `Coil_FL/FR/RL/RR` | Spring graphics (yellow), children of `Body`. A Stretch To constraint points each one at its `Susp` bone |
| `Steer_FL/FR/RL/RR` | Hidden steering pivots (children of `Susp`), driven by `steering`, `SteerCtrl` and `rear_ratio`. **Brakes are parented here** |
| `Wheel_FL/FR/RL/RR` | Wheel spin, driven by `travel` and the wheel's `radius`. Shown as green wheel arrows. Children of `Steer` |

Positive `steering` turns left; negative turns right.

## Troubleshooting

| Problem | Fix |
| --- | --- |
| "front wheels are not in front of the rear wheels" or "left and right wheels look swapped" | Set the **Forward Axis** to the direction your vehicle really faces, or swap the wheel slots |
| A red warning in Setup says a tyre is on the wrong side, or the front is behind the rear | Swap the tyres between the slots (Left and Right are as seen from the driver's seat, looking forward), or fix the **Forward Axis**. The warning disappears when it looks right |
| "Brakes must be separate objects from the wheels" or "Each brake slot needs its own object" | Give every brake slot its own object, and not one of the wheel objects |
| The rear wheels do not steer | **Rear-Wheel Steering** is a switch and it is off by default. Turn it on (Setup, or the toggle in Rig Controls) and set an Amount other than 0 |
| Nothing moves | Enter **Pose mode** and move the blue **Root** outline (not the armature object) |
| Wheels do not spin when the vehicle turns | The live spin only follows Root's local Y movement. Press **Bake Motion**, or use Follow Path |
| No dive, squat or bounce | These need **Bake Motion** with the matching options ticked, and a rig built with the current version |
| Body twitches | Raise *Dynamics Smoothing* or use eased keyframes instead of linear ones |
| A wheel hangs in the air over a dip | Raise `susp_down`, or lower `body_follow` |
| I cannot see the controllers | Enter **Pose mode** and make sure *Overlays > Bones* is on. Parts hidden behind the car are not drawn: orbit the view or turn on *Manage > X-Ray Controllers* |
| Rigs built before 1.2 look different or lack features | Press **Update Rig** (Rig Controls > Manage) to rebuild it |
| I want to see the bones that are hidden | **Manage > Show Mechanical Bones** |
| The controllers look too big, small or thin | Change the bone's *Custom Shape > Scale* or *Wire Width* in the Bone properties |
| The vehicle does not follow the path | Pick a *curve* object (not a mesh) as the Path, and make sure the frame range has at least two frames |
| The steering looks twitchy after Follow Path | Raise *Steering Smoothing* in Motion & Bake and press Follow Path again |
| The keys do nothing while driving | The keys only work after you press **Drive with WASD** and while the drive is running (the status bar shows the keys). Esc ends it |
| The vehicle hardly steers at speed | That is the *Grip* limit. Raise *Grip*, or slow down for the bend, as in a real car |
| The recording replaced my animation | Press **Ctrl+Z** once after finishing to undo the whole drive. Recording replaces the Root's keys on the frames you drive |
| No spring bounce after driving | Spring response is baked when you finish a recording. Make sure *Bake Spring Response* is on in Motion & Bake |
| Wheels are the wrong size | Untick *Auto Radius* and enter the radius, or edit the wheel's `radius` in the Wheels panel |

If the rig fails to build, Blender's system console (*Window > Toggle System Console* on Windows) shows the
details. Please include it when you report a problem.

## Current limitations

- Four wheels only (cars, small trucks, buggies...).
- Controller shapes are sized when the rig is built, from your wheels and body at that moment.
- The wheel centre is placed straight above the contact point, which is slightly off on steep slopes.
- Dynamics and springs need a bake (they depend on motion history). They are a filtered response to your Root
  animation and the ground, not a full physics simulation: no wheel hop and no airborne behaviour.
- Follow Path uses the first spline of the curve and keeps the car on the ground level unless *Follow Path Height*
  is on.
- WASD driving uses a simple, forgiving car model (grip-limited steering, no skidding or drifting). Spring response
  is baked when a recording finishes, so it is not live while you drive.
- The body tilts about a point on the ground below the middle of the wheelbase, so tall bodies sway slightly
  sideways in corners.
- Keep the armature object's scale uniform.

## Roadmap

- More axles for trucks and buses, and tracked vehicles
- Drift and skidding
- Light helpers and a follow-camera helper
- More controller styles

## Contact and support

Questions, ideas or bug reports are welcome:

- Facebook: [facebook.com/sanjaya3d](https://facebook.com/sanjaya3d)
- Review: [Drive-Rig on the Blender extensions site](https://extensions.blender.org/author/6549/) - a review there helps a lot

## License

GPL-3.0-or-later. See `LICENSE`. Copyright (C) 2026 Sanjaya3D.

## Changelog

- **1.5.0** - Follow Path and WASD driving moved out of Rig Controls into their own
  **Animation** tab, with a `WASD | Follow Path` switch at the top. Follow Path gains a live **Position on Path** value bar
  (drag it and the vehicle moves along the curve; 0 = back at the start), **Start Offset**, **Follow Curve** and a
  **Fixed Position** mode with a **Key Position** button, like the Follow Path constraint. Rear-wheel steering is now a switch (off by default, for vehicles that have it)
  with an Amount slider that greys out while it is off; it applies to the steering, Auto Steer and WASD driving.
  Setup: **Direction** is now its own section between Body and Wheels, shown as four buttons. **Remove Rig** is red,
  and a new red **Update Rig** button rebuilds the rig from the Setup settings (with a confirmation) and keeps your tuning.
  About: the GitHub button is gone and a **Review** button links to the extensions page.
- **1.4.0** - Setup panel: wheels and brakes in a Left | Right, Front / Rear grid that matches
  the car, a reminder to pick the correct side tyre, and live red warnings for swapped sides, a wrong Forward Axis, an
  object used twice, and a brake that sits by a different wheel than its slot. Includes everything from 1.3.0.
- **1.3.0** - Drive with WASD: drive the vehicle in the viewport with the keyboard (W gas, S brake and reverse, A and D
  steer, Space handbrake, Shift boost) with live steering, wheel spin, suspension and body lean. Optionally records the
  drive as keyframes and bakes the wheel spin, dynamics and springs. Grip-limited steering, rear steering supported.
- **1.2.0** - New controller look: bright, colour-coded outlines (blue Root outline with arrows, yellow steering
  wheel above the roof, green wheel arrows, yellow springs, orange ground brackets, green body arrows) placed outside
  the car and no longer drawn through it (X-ray is a toggle). Brakes that steer and follow the suspension without
  spinning. Rear-wheel steering with correct four-wheel geometry. Follow Path with Auto Steer. Every wheel now has a
  steering bone, and the suspension and springs sit outboard of the wheels. Rebuild older rigs to get all of this.
- **1.1.0** - First set of controllers, hidden mechanical bones, a toggle in the Manage panel.
- **1.0.0** - First release as **Drive-Rig** (formerly *Open Vehicle Rig*, versions 0.1 to 0.4): rig builder, wheel
  spin, Ackermann steering, ground detection, independent suspension, body pitch and roll, body dynamics, spring
  response and motion baking.
