"""
Test script to verify rotation matrix convention.

This helps diagnose the sign error in the Sango survey optimization.
"""

import numpy as np
from scipy.spatial.transform import Rotation

# Test data from Sango survey
heading = 96  # degrees
pitch = -57   # degrees (negative = nose down)
roll = 0      # degrees

print("="*60)
print("ROTATION CONVENTION TEST")
print("="*60)

print(f"\nInput Euler angles:")
print(f"  Heading: {heading}° (East of North)")
print(f"  Pitch: {pitch}° (Nose DOWN)")
print(f"  Roll: {roll}°")

# Convert to axis-angle
heading_rad = np.deg2rad(heading)
pitch_rad = np.deg2rad(pitch)
roll_rad = np.deg2rad(roll)

# Create rotation
rot = Rotation.from_euler('ZYX', [heading_rad, pitch_rad, roll_rad], degrees=False)
axis_angle = rot.as_rotvec()
rot_matrix = rot.as_matrix()

print(f"\nAxis-angle representation:")
print(f"  [{axis_angle[0]:.4f}, {axis_angle[1]:.4f}, {axis_angle[2]:.4f}] rad")
print(f"  Magnitude: {np.linalg.norm(axis_angle):.4f} rad = {np.rad2deg(np.linalg.norm(axis_angle)):.1f}°")

print(f"\nRotation matrix:")
print(rot_matrix)

# Test: What direction does the camera Z-axis point in world coordinates?
# Camera Z-axis in camera frame is [0, 0, 1]
camera_z_axis_cam = np.array([0, 0, 1])

# Transform to world frame
# If rotation is CAMERA-TO-WORLD: use R @ vector
# If rotation is WORLD-TO-CAMERA: use R.T @ vector

camera_z_world_direct = rot_matrix @ camera_z_axis_cam
camera_z_world_transposed = rot_matrix.T @ camera_z_axis_cam

print(f"\nCamera Z-axis (optical axis) in world frame:")
print(f"  Using R @ cam_z:   {camera_z_world_direct}")
print(f"  Using R.T @ cam_z: {camera_z_world_transposed}")

print(f"\nExpected for downward-facing camera (pitch=-57°):")
print(f"  Should point mostly DOWNWARD (negative Z component)")
print(f"  With heading=96° (East), should also have X/Y components")

# Check which one makes sense
if camera_z_world_direct[2] < -0.5:
    print(f"\n✓ R @ cam_z gives downward direction (Z={camera_z_world_direct[2]:.3f})")
    print(f"  → Rotation matrix is CAMERA-TO-WORLD")
elif camera_z_world_transposed[2] < -0.5:
    print(f"\n✓ R.T @ cam_z gives downward direction (Z={camera_z_world_transposed[2]:.3f})")
    print(f"  → Rotation matrix is WORLD-TO-CAMERA")

# Now test projection
print(f"\n" + "="*60)
print("PROJECTION TEST")
print("="*60)

# Camera position (absolute coords for clarity)
cam_pos = np.array([411776.69, 7769236.5, 873.43])

# Ground point (absolute coords)
gcp_pos = np.array([411621.71, 7768887.67, 536.06])

print(f"\nCamera position: {cam_pos}")
print(f"GCP position: {gcp_pos}")
print(f"GCP is {cam_pos[2] - gcp_pos[2]:.2f}m BELOW camera")

# Vector from camera to GCP
rel = gcp_pos - cam_pos
print(f"\nVector (GCP - camera): {rel}")
print(f"  Z component: {rel[2]:.2f}m (negative = point is below camera)")

# Transform to camera coordinates
# Test both conventions

cam_coords_direct = rot_matrix @ rel
cam_coords_transposed = rot_matrix.T @ rel

print(f"\nGCP in camera coordinates:")
print(f"  Using R @ rel:   {cam_coords_direct}")
print(f"  Using R.T @ rel: {cam_coords_transposed}")

print(f"\nFor valid projection, cam.Z must be POSITIVE (point in front of camera)")
if cam_coords_direct[2] > 0:
    print(f"  ✓ R @ rel gives positive Z ({cam_coords_direct[2]:.2f})")
    print(f"    → Use R for WORLD-TO-CAMERA projection")
    print(f"    → This is CORRECT if rot_matrix is CAMERA-TO-WORLD")
elif cam_coords_transposed[2] > 0:
    print(f"  ✓ R.T @ rel gives positive Z ({cam_coords_transposed[2]:.2f})")
    print(f"    → Use R.T for WORLD-TO-CAMERA projection")
    print(f"    → This is CORRECT if rot_matrix is WORLD-TO-CAMERA")

print(f"\n" + "="*60)
print("DIAGNOSIS")
print("="*60)

print("""
The projection code uses:
  cam = (cam_rot @ rel.T).T

This means it expects cam_rot to be WORLD-TO-CAMERA.

But scipy.Rotation.from_euler() creates a rotation that transforms
vectors FROM the reference frame TO the rotated frame.

For Euler angles representing camera orientation, this is WORLD-TO-CAMERA.

So the convention should be CORRECT.

The issue might be:
1. Sign of Z in world coordinates (maybe Z-down instead of Z-up?)
2. Euler angle interpretation (extrinsic vs intrinsic)
3. GCP Z-coordinates are wrong
""")

