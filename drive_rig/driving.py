# SPDX-License-Identifier: GPL-3.0-or-later
"""Driving physics for the WASD drive mode (plain Python, no Blender needed).

A small, forgiving car model made to feel good on a keyboard:

- the throttle accelerates, brakes, reverses and coasts the way a car does
- the steering input eases towards the key you hold and eases back when you let go
- the steering angle shrinks as speed rises so the car stays within its grip (a lateral-acceleration limit)
- the car turns with the kinematic bicycle model, including optional rear-wheel steering

All distances are in scene units and all times in seconds; angles are radians.
"""

import math
from dataclasses import dataclass


@dataclass
class DriveParams:
    max_speed: float                  # top forward speed
    accel: float                      # acceleration with the throttle down
    brake: float                      # braking deceleration
    wheelbase: float                  # distance between the axles
    max_steer: float = math.radians(35.0)   # steering angle at full lock
    grip: float = 12.0                # largest sideways acceleration before the steering is reduced
    steer_rate: float = 3.0           # how fast the steering eases towards the key (full lock per 1/rate seconds)
    steer_return: float = 5.0         # how fast it eases back to straight when no key is held
    coast: float = 1.5                # deceleration when no pedal is pressed
    handbrake: float = 22.0           # deceleration with the handbrake
    reverse_fraction: float = 0.35    # reverse top speed as a fraction of max_speed
    boost: float = 1.6                # top speed and acceleration multiplier while boosting
    rear_ratio: float = 0.0           # rear steering angle as a fraction of the front angle


def clamp(value, low, high):
    return max(low, min(high, value))


def approach(value, target, step):
    """Move value towards target by at most step."""
    if value < target:
        return min(value + step, target)
    return max(value - step, target)


class DriveSim:
    """The state of the car: position, heading, speed and steering."""

    def __init__(self, params, x=0.0, y=0.0, heading=0.0, speed=0.0):
        self.p = params
        self.x = x
        self.y = y
        self.psi = heading            # heading angle, counter-clockwise from +X
        self.speed = speed            # signed speed along the heading (negative = reversing)
        self.steer = 0.0              # steering input state, -1 (right) .. +1 (left)
        self.steer_angle = 0.0        # actual centre steering angle of the front wheels
        self.distance = 0.0           # signed distance driven along the heading
        self.yaw_rate = 0.0
        self.accel_long = 0.0         # longitudinal acceleration of the last step
        self.accel_lat = 0.0          # sideways acceleration of the last step (+ = towards the left)

    @property
    def heading(self):
        return (math.cos(self.psi), math.sin(self.psi))

    def update(self, dt, throttle=0.0, steer_input=0.0, handbrake=False, boost=False):
        """Advance the car by dt seconds.

        throttle: +1 = gas (W), -1 = brake / reverse (S).
        steer_input: +1 = left (A), -1 = right (D).
        """
        if dt <= 0.0:
            return
        p = self.p
        throttle = clamp(throttle, -1.0, 1.0)
        top = p.max_speed * (p.boost if boost else 1.0)
        accel = p.accel * (p.boost if boost else 1.0)
        reverse_top = p.max_speed * p.reverse_fraction

        # ---- speed
        before = self.speed
        v = before
        if handbrake:
            v = approach(v, 0.0, p.handbrake * dt)
        elif throttle > 0.0:
            if v < 0.0:
                v = min(0.0, v + p.brake * dt)                     # brake out of a reverse first
            elif v < top:
                v = min(top, v + accel * throttle * dt)
        elif throttle < 0.0:
            if v > 0.0:
                v = max(0.0, v - p.brake * -throttle * dt)         # brake
            else:
                v = max(-reverse_top, v + 0.6 * accel * throttle * dt)   # then reverse
        else:
            v = approach(v, 0.0, p.coast * dt)
        if v > top:                                                # e.g. boost let go: ease back to the top speed
            v = max(top, v - 2.0 * p.coast * dt)
        self.speed = v

        # ---- steering input, eased
        target = clamp(steer_input, -1.0, 1.0)
        if target == 0.0:
            rate = p.steer_return
        elif self.steer * target < 0.0:
            rate = 2.0 * p.steer_rate                              # swinging to the other side is quicker
        else:
            rate = p.steer_rate
        self.steer = approach(self.steer, target, rate * dt)

        # ---- the grip limit: tan(angle) * (1 - q) * v^2 / wheelbase <= grip
        q = p.rear_ratio
        limit = p.max_steer
        if v * v > 1e-9:
            limit = min(limit, math.atan(p.grip * p.wheelbase / (v * v * max(1.0 - q, 0.05))))
        self.steer_angle = self.steer * limit

        # ---- kinematic bicycle model (reference point = middle of the wheelbase)
        tan_front = math.tan(self.steer_angle)
        tan_rear = q * tan_front
        self.yaw_rate = v * (tan_front - tan_rear) / p.wheelbase
        slip = v * (tan_front + tan_rear) / 2.0                    # sideways speed of the middle (+ = left)
        mid = self.psi + 0.5 * self.yaw_rate * dt
        c, s = math.cos(mid), math.sin(mid)
        self.x += (v * c - slip * s) * dt
        self.y += (v * s + slip * c) * dt
        self.psi += self.yaw_rate * dt
        self.distance += v * dt
        self.accel_long = (v - before) / dt
        self.accel_lat = v * self.yaw_rate
