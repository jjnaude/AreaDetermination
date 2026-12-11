"""
Systematically test all rotation conventions to find which one works.

Given:
- Camera pitch = -57° (nose down for aerial photography)
- Camera should point DOWNWARD
- GCPs are BELOW the camera by ~337m
"""

import numpy as np
from scipy.spatial.transform import Rotation

# Camera data
heading, pitch, roll = 96, -57, 0

print("="*80)
print("SYSTEMATIC ROTATION CONVENTION SEARCH")
print("="*80)

print(f"\nInput: Heading={heading}°, Pitch={pitch}°, Roll={roll}°")
print(f"Goal: Find convention where camera optical axis points DOWN in world")
print(f"      (World Z component should be NEGATIVE)")

# Test all combinations
euler_orders = ['XYZ', 'XZY', 'YXZ', 'YZX', 'ZXY', 'ZYX']
angle_combinations = [
    ([heading, pitch, roll], "H, P, R"),
    ([roll, pitch, heading], "R, P, H"),
    ([pitch, roll, heading], "P, R, H"),
    ([heading, roll, pitch], "H, R, P"),
    ([roll, heading, pitch], "R, H, P"),
    ([pitch, heading, roll], "P, H, R"),
]

sign_flips = [
    ([1, 1, 1], "No flip"),
    ([1, -1, 1], "Flip pitch"),
    ([-1, 1, 1], "Flip heading"),
    ([1, 1, -1], "Flip roll"),
    ([1, -1, -1], "Flip pitch & roll"),
]

# Camera axes to test (which axis is "forward" in camera frame?)
camera_forward_axes = [
    (np.array([0, 0, 1]), "Z+", "Standard CV"),
    (np.array([0, 1, 0]), "Y+", "OpenGL/Graphics"),
    (np.array([1, 0, 0]), "X+", "Unusual"),
]

print(f"\n{'Order':<6} {'Angles':<12} {'Signs':<18} {'Cam Fwd':<8} {'Optical Axis in World':<30} {'Result':<10}")
print("="*80)

solutions = []

for order in euler_orders:
    for angles, angle_desc in angle_combinations:
        for signs, sign_desc in sign_flips:
            for cam_forward, cam_desc, cam_name in camera_forward_axes:
                # Apply sign flips
                angles_rad = [np.deg2rad(a * s) for a, s in zip(angles, signs)]
                
                try:
                    # Create rotation
                    rot = Rotation.from_euler(order, angles_rad, degrees=False)
                    rot_inv = rot.inv()
                    
                    # Test both rot and rot.inv()
                    for use_inv, inv_desc in [(False, "direct"), (True, "inverted")]:
                        r = rot_inv if use_inv else rot
                        rot_matrix = r.as_matrix()
                        
                        # Transform camera forward axis to world
                        cam_in_world = rot_matrix.T @ cam_forward
                        
                        # Check if pointing down
                        if cam_in_world[2] < -0.3:  # Significant downward component
                            result = "✓ DOWN"
                            desc = f"{order:<6} {angle_desc:<12} {sign_desc:<18} {cam_desc:<8} [{cam_in_world[0]:6.3f}, {cam_in_world[1]:6.3f}, {cam_in_world[2]:6.3f}] {result}"
                            print(desc)
                            
                            solutions.append({
                                'order': order,
                                'angles': angle_desc,
                                'signs': sign_desc,
                                'cam_forward': cam_desc,
                                'inverted': use_inv,
                                'axis_in_world': cam_in_world,
                                'axis_angle': r.as_rotvec()
                            })
                except:
                    pass

print(f"\n{'='*80}")
print(f"FOUND {len(solutions)} WORKING SOLUTION(S)")
print(f"{'='*80}")

if solutions:
    print("\nWorking solutions:")
    for i, sol in enumerate(solutions, 1):
        print(f"\n{i}. Order={sol['order']}, Angles={sol['angles']}, {sol['signs']}")
        print(f"   Camera forward={sol['cam_forward']}, Inverted={sol['inverted']}")
        print(f"   Optical axis in world: {sol['axis_in_world']}")
        print(f"   Axis-angle: [{sol['axis_angle'][0]:.4f}, {sol['axis_angle'][1]:.4f}, {sol['axis_angle'][2]:.4f}]")
        
        # Test projection
        # GCP below camera
        gcp_rel = np.array([-154.98, -348.83, -337.37])  # GCP - Camera
        
        rot_matrix = Rotation.from_rotvec(sol['axis_angle']).as_matrix()
        gcp_in_cam = rot_matrix @ gcp_rel
        
        print(f"   Test projection (GCP below camera):")
        print(f"     GCP in camera frame: [{gcp_in_cam[0]:.1f}, {gcp_in_cam[1]:.1f}, {gcp_in_cam[2]:.1f}]")
        
        if gcp_in_cam[2] > 0:
            print(f"     ✓ Z={gcp_in_cam[2]:.1f} (POSITIVE, can project!)")
        else:
            print(f"     ✗ Z={gcp_in_cam[2]:.1f} (NEGATIVE, projection fails!)")
else:
    print("\n❌ No solutions found!")
    print("This might indicate:")
    print("  1. World coordinate system has Z pointing DOWN (not UP)")
    print("  2. Need to test with actual projection to verify")

