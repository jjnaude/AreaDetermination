"""
Test the fixed conversion to verify rotation points downward.
"""

import numpy as np
from scipy.spatial.transform import Rotation

# Original angles from CSV
heading, pitch, roll = 96, -57, 0

print("="*70)
print("TESTING ROTATION FIX")
print("="*70)

print(f"\nInput: Heading={heading}°, Pitch={pitch}°, Roll={roll}°")
print(f"Expected: Camera pointing DOWN and EAST")

# Original conversion (WRONG)
print("\n" + "-"*70)
print("BEFORE FIX (without .inv()):")
print("-"*70)

heading_rad = np.deg2rad(heading)
pitch_rad = np.deg2rad(pitch)
roll_rad = np.deg2rad(roll)

rot_original = Rotation.from_euler('ZYX', [heading_rad, pitch_rad, roll_rad])
axis_angle_original = rot_original.as_rotvec()
rot_matrix_original = rot_original.as_matrix()

cam_z = np.array([0, 0, 1])
cam_z_world_original = rot_matrix_original.T @ cam_z  # Camera-to-world

print(f"Axis-angle: [{axis_angle_original[0]:.4f}, {axis_angle_original[1]:.4f}, {axis_angle_original[2]:.4f}]")
print(f"Camera Z-axis in world: [{cam_z_world_original[0]:.3f}, {cam_z_world_original[1]:.3f}, {cam_z_world_original[2]:.3f}]")
if cam_z_world_original[2] < -0.3:
    print("✓ Points DOWNWARD")
else:
    print(f"✗ Points UPWARD (Z = {cam_z_world_original[2]:.3f}) - WRONG!")

# Fixed conversion (WITH .inv())
print("\n" + "-"*70)
print("AFTER FIX (with .inv()):")
print("-"*70)

rot_fixed = Rotation.from_euler('ZYX', [heading_rad, pitch_rad, roll_rad])
rot_fixed = rot_fixed.inv()  # INVERT
axis_angle_fixed = rot_fixed.as_rotvec()
rot_matrix_fixed = rot_fixed.as_matrix()

cam_z_world_fixed = rot_matrix_fixed.T @ cam_z  # Camera-to-world

print(f"Axis-angle: [{axis_angle_fixed[0]:.4f}, {axis_angle_fixed[1]:.4f}, {axis_angle_fixed[2]:.4f}]")
print(f"Camera Z-axis in world: [{cam_z_world_fixed[0]:.3f}, {cam_z_world_fixed[1]:.3f}, {cam_z_world_fixed[2]:.3f}]")
if cam_z_world_fixed[2] < -0.3:
    print(f"✓ Points DOWNWARD (Z = {cam_z_world_fixed[2]:.3f}) - CORRECT!")
else:
    print(f"✗ Still pointing UP (Z = {cam_z_world_fixed[2]:.3f})")

# Test projection with fixed rotation
print("\n" + "-"*70)
print("PROJECTION TEST WITH FIXED ROTATION:")
print("-"*70)

# GCP below camera
rel = np.array([-154.98, -348.83, -337.37])  # GCP - Camera

# Project with fixed rotation (expect positive Z)
cam_coords_fixed = rot_matrix_fixed @ rel

print(f"GCP vector (GCP - Camera): {rel}")
print(f"GCP in camera coords (R @ rel): [{cam_coords_fixed[0]:.2f}, {cam_coords_fixed[1]:.2f}, {cam_coords_fixed[2]:.2f}]")

if cam_coords_fixed[2] > 0:
    print(f"✓ Z = {cam_coords_fixed[2]:.2f}m (POSITIVE = in front of camera, can project!)")
else:
    print(f"✗ Z = {cam_coords_fixed[2]:.2f}m (NEGATIVE = behind camera, projection fails!)")

print("\n" + "="*70)
print("CONCLUSION")
print("="*70)

if cam_z_world_fixed[2] < -0.3 and cam_coords_fixed[2] > 0:
    print("\n✅ FIX IS CORRECT!")
    print("   - Camera now points downward")
    print("   - GCPs project correctly (positive Z in camera frame)")
    print("\nRegenerate sango_survey.json with the fixed script and re-run optimization.")
else:
    print("\n❌ FIX DOESN'T FULLY WORK")
    print("   Need to investigate further.")

