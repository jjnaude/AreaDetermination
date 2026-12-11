#!/usr/bin/env python3
"""
Detailed debug script to understand the conversion issue.
"""

import torch
import numpy as np
from solver import axis_angle_to_matrix

# Test with zero rotation
zero_rotation = torch.tensor([0.0, 0.0, 0.0])
rot_matrix = axis_angle_to_matrix(zero_rotation.unsqueeze(0))[0].cpu().numpy()

print("=== ZERO ROTATION TEST ===")
print("Original rotation: [0, 0, 0]")
print("Rotation matrix:")
print(rot_matrix)

# Extract axes
right = rot_matrix[:, 0]
up = rot_matrix[:, 1] 
forward = rot_matrix[:, 2]

print(f"\nExtracted axes:")
print(f"Right (X): {right}")
print(f"Up (Y): {up}")
print(f"Forward (Z): {forward}")

# Apply camera convention (flip forward)
forward_camera = -forward
print(f"\nForward after camera convention flip: {forward_camera}")

# Now convert back
print(f"\n=== CONVERTING BACK ===")
print(f"Input forward: {forward_camera}")
print(f"Input up: {up}")

# Compute right vector (forward × up)
right_computed = np.cross(forward_camera, up)
right_computed = right_computed / np.linalg.norm(right_computed)
print(f"Computed right: {right_computed}")

# Recompute up to ensure orthogonality
up_recomputed = np.cross(right_computed, forward_camera)
print(f"Recomputed up: {up_recomputed}")

# Build rotation matrix
rot_matrix_back = np.column_stack([right_computed, up_recomputed, forward_camera])
print(f"\nRotation matrix back:")
print(rot_matrix_back)

# Check determinant
det = np.linalg.det(rot_matrix_back)
print(f"Determinant: {det}")

# Convert back to axis-angle
try:
    from scipy.spatial.transform import Rotation
    r = Rotation.from_matrix(rot_matrix_back)
    axis_angle_back = r.as_rotvec()
    print(f"Axis-angle back: {axis_angle_back}")
except Exception as e:
    print(f"Error converting back: {e}")

print(f"\n=== COMPARISON ===")
print(f"Original: [0, 0, 0]")
print(f"Converted back: {axis_angle_back}")
print(f"Difference: {np.abs(axis_angle_back - np.array([0, 0, 0]))}")
