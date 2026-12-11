"""
Diagnose the rotation convention issue with Sango survey data.

Tests different Euler angle conventions to find which one correctly
represents a downward-facing camera.
"""

import numpy as np
from scipy.spatial.transform import Rotation

# Sango camera data
heading = 96   # degrees (East of North)
pitch = -57    # degrees (nose DOWN for aerial photography)
roll = 0       # degrees

print("="*70)
print("EULER ANGLE CONVENTION DIAGNOSIS")
print("="*70)

print(f"\nInput angles:")
print(f"  Heading: {heading}° (96° clockwise from North = ESE direction)")
print(f"  Pitch: {pitch}° (nose DOWN by 57°)")
print(f"  Roll: {roll}°")

print(f"\nExpected camera orientation:")
print(f"  - Should be pointing DOWNWARD and EAST")
print(f"  - Optical axis (Z in camera frame) should point down and east in world")
print(f"  - In world frame: Z+ is UP, so camera Z should have large NEGATIVE Z component")

# Test different Euler conventions
conventions = [
    ('ZYX', 'Heading-Pitch-Roll (typical aerial)'),
    ('XYZ', 'Roll-Pitch-Heading'),
    ('ZXY', 'Heading-Roll-Pitch'),
    ('YXZ', 'Pitch-Roll-Heading'),
]

heading_rad = np.deg2rad(heading)
pitch_rad = np.deg2rad(pitch)
roll_rad = np.deg2rad(roll)

print(f"\n" + "="*70)
print("TESTING EULER CONVENTIONS")
print("="*70)

for conv, desc in conventions:
    print(f"\n{conv} ({desc}):")
    
    rot = Rotation.from_euler(conv, [heading_rad, pitch_rad, roll_rad], degrees=False)
    rot_matrix = rot.as_matrix()
    
    # Camera Z-axis (optical axis) in camera frame
    cam_z_in_cam = np.array([0, 0, 1])
    
    # Transform to world frame (use R.T for camera-to-world)
    cam_z_in_world = rot_matrix.T @ cam_z_in_cam
    
    print(f"  Camera Z-axis in world: [{cam_z_in_world[0]:7.3f}, {cam_z_in_world[1]:7.3f}, {cam_z_in_world[2]:7.3f}]")
    
    # Check if it points downward
    if cam_z_in_world[2] < -0.3:  # Should have negative Z (downward)
        print(f"  ✓ Points DOWNWARD (world Z = {cam_z_in_world[2]:.3f})")
    else:
        print(f"  ✗ Doesn't point down enough (world Z = {cam_z_in_world[2]:.3f})")

# Now test what the CURRENT code produces
print(f"\n" + "="*70)
print("CURRENT CODE CONVENTION (ZYX)")
print("="*70)

rot = Rotation.from_euler('ZYX', [heading_rad, pitch_rad, roll_rad], degrees=False)
axis_angle = rot.as_rotvec()
rot_matrix = rot.as_matrix()

print(f"\nAxis-angle: [{axis_angle[0]:.4f}, {axis_angle[1]:.4f}, {axis_angle[2]:.4f}]")
print(f"  (From sango_survey.json: [0.8261, -0.7438, 1.5215])")

# Test projection
print(f"\n" + "="*70)
print("PROJECTION TEST")
print("="*70)

# Camera and GCP positions (relative to scene center as in JSON)
cam_pos_rel = np.array([262.53125, -7.5, -12.04803466796875])
gcp_pos_rel = np.array([107.55522, -356.33039, -349.41878])

scene_center = np.array([411514.15625, 7769244, 885.47802734375])

cam_pos_abs = cam_pos_rel + scene_center
gcp_pos_abs = gcp_pos_rel + scene_center

print(f"\nPositions (absolute):")
print(f"  Camera: E={cam_pos_abs[0]:.2f}, N={cam_pos_abs[1]:.2f}, Alt={cam_pos_abs[2]:.2f}m")
print(f"  GCP:    E={gcp_pos_abs[0]:.2f}, N={gcp_pos_abs[1]:.2f}, Alt={gcp_pos_abs[2]:.2f}m")
print(f"  GCP is {cam_pos_abs[2] - gcp_pos_abs[2]:.2f}m BELOW camera ✓")

# Vector from camera to GCP (in world frame)
rel = gcp_pos_abs - cam_pos_abs
print(f"\nVector (GCP - camera) in world frame:")
print(f"  [{rel[0]:8.2f}, {rel[1]:8.2f}, {rel[2]:8.2f}]")
print(f"  Z = {rel[2]:.2f}m (negative = GCP below camera)")

# Transform to camera frame using WORLD-TO-CAMERA rotation
cam_coords = rot_matrix @ rel

print(f"\nGCP in camera coordinates (using R @ rel):")
print(f"  [{cam_coords[0]:8.2f}, {cam_coords[1]:8.2f}, {cam_coords[2]:8.2f}]")

if cam_coords[2] > 0:
    print(f"  ✓ Z = {cam_coords[2]:.2f}m (POSITIVE = in front of camera)")
    print(f"  ✓ Projection will work correctly")
else:
    print(f"  ✗ Z = {cam_coords[2]:.2f}m (NEGATIVE = behind camera!)")
    print(f"  ✗ Projection will FAIL or give wrong results")
    print(f"\n  🔧 FIX: Rotation matrix should be TRANSPOSED")
    
    # Try with transpose
    cam_coords_fixed = rot_matrix.T @ rel
    print(f"\nGCP in camera coordinates (using R.T @ rel):")
    print(f"  [{cam_coords_fixed[0]:8.2f}, {cam_coords_fixed[1]:8.2f}, {cam_coords_fixed[2]:8.2f}]")
    
    if cam_coords_fixed[2] > 0:
        print(f"  ✓ Z = {cam_coords_fixed[2]:.2f}m (POSITIVE = works!)")
        print(f"\n  💡 SOLUTION: In project_point(), change:")
        print(f"      cam = (cam_rot @ rel.T).T")
        print(f"  to:")
        print(f"      cam = (cam_rot.T @ rel.T).T")
        print(f"  or equivalently:")
        print(f"      cam = (cam_rot.transpose(1, 2) @ rel.unsqueeze(-1)).squeeze(-1)")

print(f"\n" + "="*70)
print("SUMMARY")
print("="*70)

print("""
The issue is likely one of:
1. Rotation matrix needs to be transposed in project_point()
2. Euler angle convention needs to change
3. axis_angle_to_matrix() produces wrong rotation convention
""")

