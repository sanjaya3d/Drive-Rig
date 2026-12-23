# SPDX-License-Identifier: GPL-3.0-or-later
# Drive-Rig - constraint-based rigs for cars and other wheeled vehicles.
# Copyright (C) 2026 Sanjaya3D (facebook.com/sanjaya3d, github.com/sanjaya3d)

from . import operators, panels, preferences, properties

_modules = (properties, operators, panels, preferences)


def register():
    for module in _modules:
        module.register()


def unregister():
    for module in reversed(_modules):
        module.unregister()
