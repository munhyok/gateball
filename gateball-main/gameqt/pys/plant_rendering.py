#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Render detected positions as schematic tree/rock meshes, not reconstructed plants."""
from __future__ import annotations
import numpy as np


def add_detected_plants(plotter, objects, surface_z, config, prefix="detected_plant"):
    # Deferred import keeps headless geometry/unit tests independent of VTK.
    import pyvista as pv

    label_points, labels = [], []
    for obj in objects:
        name = obj["name"]
        obj_id = obj["id"]
        cx, cy = (float(v) for v in obj["centroid_mm"])
        poly = np.asarray(obj["polygon_mm"], dtype=np.float64).reshape(-1, 2)
        if len(poly) < 3:
            continue
        z = float(surface_z(cx, cy))
        if not np.isfinite(z):
            z = 0.0
        xmin, ymin, xmax, ymax = obj["bbox_mm"]
        width, depth = max(xmax - xmin, 4.), max(ymax - ymin, 4.)
        height = float(obj["display_height_mm"])
        color = "#43a85c" if name == "tree" else "#9ca3af"
        key = f"{prefix}_{obj_id}"

        if config.show_projection_outline:
            # Polygon is the detected image silhouette projected on the field.
            # A visible outline makes proxy size/placement errors inspectable.
            zs = np.array([float(surface_z(float(x), float(y))) for x, y in poly])
            zs = np.where(np.isfinite(zs), zs, z) + 0.8
            points = np.column_stack((poly, zs))
            faces = np.concatenate(([len(points)], np.arange(len(points)))).astype(np.int64)
            footprint = pv.PolyData(points, faces).triangulate()
            plotter.add_mesh(footprint, color=color, opacity=.30, name=f"{key}_projection",
                             pickable=False, render=False)
            plotter.add_lines(np.vstack((points, points[:1])), color=color, width=2,
                              connected=True, name=f"{key}_outline")

        if name == "tree":
            trunk_h = height * .58
            trunk = pv.Cylinder(center=(cx, cy, z + trunk_h / 2), direction=(0, 0, 1),
                                radius=max(1.2, min(width, depth) * .10),
                                height=trunk_h, resolution=12)
            plotter.add_mesh(trunk, color="#825337", smooth_shading=True,
                             name=f"{key}_trunk", pickable=False, render=False)
            crown = pv.Sphere(radius=1., theta_resolution=18, phi_resolution=12)
            crown.scale((width * .48, depth * .48, height * .35), inplace=True)
            crown.translate((cx, cy, z + height * .65), inplace=True)
            plotter.add_mesh(crown, color="#359b4b", smooth_shading=True,
                             name=f"{key}_crown", pickable=False, render=False)
        elif name == "rock":
            rock = pv.Sphere(radius=1., theta_resolution=10, phi_resolution=8)
            rock.scale((width * .48, depth * .48, height / 2), inplace=True)
            rock.translate((cx, cy, z + height / 2), inplace=True)
            plotter.add_mesh(rock, color="#8b9199", smooth_shading=False,
                             name=f"{key}_rock", pickable=False, render=False)
        label_points.append((cx, cy, z + height + 4))
        labels.append(obj_id)

    if config.show_labels and labels:
        # ASCII IDs: the corresponding Korean names/coordinates are in the Qt table.
        plotter.add_point_labels(np.asarray(label_points), labels, font_size=10,
                                 text_color="white", shape_color="#172532",
                                 shape_opacity=.65, show_points=False, always_visible=True,
                                 name=f"{prefix}_labels", render=False)
