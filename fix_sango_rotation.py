"""
Fix rotation convention for Sango survey data.

The issue: Camera moved 700m DOWN instead of adjusting orientation.
Root cause: Rotation matrix convention mismatch between CSV and solver.
"""

import json
import numpy as np
from scipy.spatial.transform import Rotation

def test_rotation_convention():
    """Test which rotation convention correctly represents a downward-facing camera."""
    
    # From CSV: heading=96°, pitch=-57°, roll=0°
    heading_deg, pitch_deg, roll_deg = 96, -57, 0
    
    print("Testing rotation conventions for downward-facing camera")
    print(f"Input: heading={heading_deg}°, pitch={pitch_deg}°, roll={roll_deg}°")
    print()
    
    # Test different conventions
    conventions = [
        ('ZYX', [heading_deg, pitch_deg, roll_deg], "Heading-Pitch-Roll (current)"),
        ('XYZ', [roll_deg, pitch_deg, heading_deg], "Roll-Pitch-Heading"),
        ('YXZ', [pitch_deg, roll_deg, heading_deg], "Pitch-Roll-Heading"),
    ]
    
    # Camera should point downward
    # Camera Z-axis in camera frame: [0, 0, 1] (forward)
    # After rotation to world: should have negative Z component (pointing down)
    
    cam_z_cam = np.array([0, 0, 1])
    
    for conv, angles, desc in conventions:
        rot = Rotation.from_euler(conv, angles, degrees=True)
        rot_matrix = rot.as_matrix()
        
        # Camera-to-world: use R.T (since R is world-to-camera)
        cam_z_world = rot_matrix.T @ cam_z_cam
        
        print(f"{conv} ({desc}):")
        print(f"  Camera Z in world: [{cam_z_world[0]:6.3f}, {cam_z_world[1]:6.3f}, {cam_z_world[2]:6.3f}]")
        
        if cam_z_world[2] < -0.5:
            print(f"  ✓ Points DOWN (world Z = {cam_z_world[2]:.3f})")
        else:
            print(f"  ✗ Not pointing down (world Z = {cam_z_world[2]:.3f})")
        print()


def fix_rotation_in_project_point():
    """
    The real issue: project_point uses cam_rot directly, but it might need cam_rot.T
    """
    print("="*70)
    print("ANALYZING project_point() FUNCTION")
    print("="*70)
    print("""
Current code:
    rel = point3d - cam_pos
    cam = (cam_rot @ rel.T).T
    u = fx * (x / z) + cx
    
This assumes cam_rot is WORLD-TO-CAMERA.

But check backprojection code (line 361):
    ray1_world = rot1.transpose(1, 2) @ ray1_cam
    
This uses rot.T to go from CAMERA-TO-WORLD, meaning rot is WORLD-TO-CAMERA.

So the convention is CONSISTENT.

BUT: Maybe the axis_angle_to_matrix() function creates the WRONG convention?
Or the Euler-to-axis-angle conversion is wrong?
    """)


if __name__ == "__main__":
    test_rotation_convention()
    fix_rotation_in_project_point()
    
    print("\n" + "="*70)
    print("HYPOTHESIS")
    print("="*70)
    print("""
The issue is likely that the rotation FROM THE CSV represents something different
than what the solver expects.

Possible issues:
1. CSV uses camera-to-world rotations, solver expects world-to-camera
2. Euler angle convention mismatch (extrinsic vs intrinsic)
3. Coordinate system handedness (right-handed vs left-handed)
4. Z-axis direction (up vs down)

RECOMMENDATION:
Check if the GCPs in sango_survey.json are correct. They should be:
- Ground points BELOW the camera
- At reasonable altitudes (not negative)
- Matching the pixel locations

If GCPs are correct, then the rotation matrix needs to be inverted/transposed.
    """)

