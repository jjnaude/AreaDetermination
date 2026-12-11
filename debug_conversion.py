#!/usr/bin/env python3
"""
Debug script to understand the conversion issue.
"""

import torch
import numpy as np
from solver import axis_angle_to_matrix

# Test with zero rotation
zero_rotation = torch.tensor([0.0, 0.0, 0.0])
rot_matrix = axis_angle_to_matrix(zero_rotation.unsqueeze(0))[0].cpu().numpy()

print("Zero rotation matrix:")
print(rot_matrix)
print(f"Determinant: {np.linalg.det(rot_matrix)}")

# Extract axes
right = rot_matrix[:, 0]
up = rot_matrix[:, 1] 
forward = rot_matrix[:, 2]

print(f"\nRight (X): {right}")
print(f"Up (Y): {up}")
print(f"Forward (Z): {forward}")

# Check if right-handed
cross_product = np.cross(up, forward)
print(f"\nUp × Forward: {cross_product}")
print(f"Should equal Right: {right}")
print(f"Dot product: {np.dot(cross_product, right)}")

# Test with a small rotation
small_rotation = torch.tensor([0.1, 0.0, 0.0])
rot_matrix_small = axis_angle_to_matrix(small_rotation.unsqueeze(0))[0].cpu().numpy()

print(f"\nSmall rotation matrix (0.1, 0, 0):")
print(rot_matrix_small)
print(f"Determinant: {np.linalg.det(rot_matrix_small)}")

right_small = rot_matrix_small[:, 0]
up_small = rot_matrix_small[:, 1]
forward_small = rot_matrix_small[:, 2]

print(f"\nRight (X): {right_small}")
print(f"Up (Y): {up_small}")
print(f"Forward (Z): {forward_small}")

# Check if right-handed
cross_product_small = np.cross(up_small, forward_small)
print(f"\nUp × Forward: {cross_product_small}")
print(f"Should equal Right: {right_small}")
print(f"Dot product: {np.dot(cross_product_small, right_small)}")
