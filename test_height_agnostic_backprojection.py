"""
Test script to verify height-agnostic backprojection computation.
"""
import numpy as np
import torch
from solve_problem import augment_ground_correspondences_with_projections
from solver import get_intrinsics

def test_height_agnostic_backprojection():
    """Test that height-agnostic backprojection correctly identifies height errors."""
    
    # Get camera intrinsics
    fx, fy, cx, cy = get_intrinsics()
    
    # Create a simple test case
    # Camera at origin, looking down the Z-axis
    camera_pose = torch.tensor([[0.0, 0.0, 100.0, 0.0, 0.0, 0.0]], dtype=torch.float32)
    
    # World point 50 meters ahead, but with WRONG height (should be 0, but listed as 10)
    world_point = [0.0, 0.0, 10.0]  # Wrong height!
    
    # Pixel should be at center of image (looking straight down)
    pixel = [cx, cy]
    
    # Create correspondence
    ground_corr = [{
        'world_point': world_point,
        'image_index': 0,
        'pixel': pixel
    }]
    
    # Augment with our new fields
    augmented = augment_ground_correspondences_with_projections(
        ground_corr, camera_pose, fx, fy, cx, cy
    )
    
    result = augmented[0]
    
    print("Test: Height-Agnostic Backprojection")
    print("=" * 60)
    print(f"Camera position: [0, 0, 100]")
    print(f"World point (with WRONG height): {world_point}")
    print(f"Pixel: [{pixel[0]:.1f}, {pixel[1]:.1f}]")
    print()
    
    # Check projected pixel
    if 'projected_pixel' in result:
        proj = result['projected_pixel']
        print(f"Projected pixel: [{proj[0]:.1f}, {proj[1]:.1f}]")
        print(f"  Reprojection error: {np.linalg.norm(np.array(pixel) - np.array(proj)):.2f} pixels")
    
    # Check backprojected point
    if 'backprojected_point' in result:
        bp = result['backprojected_point']
        print(f"Backprojected point (at z={world_point[2]}): {bp}")
        bp_error = np.linalg.norm(np.array(world_point) - np.array(bp))
        print(f"  3D error: {bp_error:.2f} meters")
    
    # Check height-agnostic backprojected point
    if 'height_agnostic_backprojected_point' in result:
        hab = result['height_agnostic_backprojected_point']
        print(f"Height-agnostic backprojected point: {hab}")
        
        # Horizontal error (should be very small)
        horiz_error = np.linalg.norm(np.array(world_point[:2]) - np.array(hab[:2]))
        print(f"  Horizontal (x,y) error: {horiz_error:.4f} meters")
        
        # Height error (should show the true height where ray intersects vertical)
        height_error = abs(world_point[2] - hab[2])
        print(f"  Height error: {height_error:.2f} meters")
        print(f"  Estimated true height: {hab[2]:.2f} meters (actual should be ~0)")
        
        total_error = np.linalg.norm(np.array(world_point) - np.array(hab))
        print(f"  Total 3D error: {total_error:.2f} meters")
    
    print()
    print("Expected behavior:")
    print("  - Horizontal error should be ~0 (camera is centered)")
    print("  - Height error should be ~10 meters (world_point height is wrong)")
    print("  - Height-agnostic point z should be ~0 (actual ground level)")
    print()
    
    # Verification
    if 'height_agnostic_backprojected_point' in result:
        hab = result['height_agnostic_backprojected_point']
        horiz_error = np.linalg.norm(np.array(world_point[:2]) - np.array(hab[:2]))
        
        if horiz_error < 0.1:  # Very small horizontal error
            print("✓ Test PASSED: Horizontal error is minimal")
        else:
            print(f"✗ Test FAILED: Horizontal error {horiz_error:.4f}m is too large")
        
        # The height should be close to 0 (actual ground level) not 10
        if abs(hab[2] - 0.0) < abs(hab[2] - 10.0):
            print("✓ Test PASSED: Height-agnostic point closer to actual ground level")
        else:
            print("✗ Test FAILED: Height-agnostic point not at expected height")

if __name__ == '__main__':
    test_height_agnostic_backprojection()

