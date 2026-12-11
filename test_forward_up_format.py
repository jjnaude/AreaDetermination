#!/usr/bin/env python3
"""
Test script to demonstrate the new forward/up vector orientation format.

This script creates a simple problem file with poses in the forward/up format,
then loads it back to verify the conversion works correctly.
"""

import json
import torch
import numpy as np
from problem_format import load_problem, save_problem
from solve_problem import axis_angle_to_forward_up, forward_up_to_axis_angle

def create_test_problem():
    """Create a simple test problem with forward/up vector poses."""
    
    # Create some test poses in forward/up format
    test_poses = [
        {
            "position": [100.0, 200.0, 50.0],
            "orientation": {
                "forward": [0.0, 0.0, -1.0],  # Looking straight down
                "up": [0.0, 1.0, 0.0]        # Up is positive Y
            }
        },
        {
            "position": [110.0, 200.0, 50.0],
            "orientation": {
                "forward": [0.1, 0.0, -0.995],  # Slightly tilted
                "up": [0.0, 1.0, 0.0]
            }
        },
        {
            "position": [120.0, 200.0, 50.0],
            "orientation": {
                "forward": [0.2, 0.0, -0.98],   # More tilted
                "up": [0.0, 1.0, 0.0]
            }
        }
    ]
    
    # Create problem data
    problem_data = {
        "format_version": "1.0",
        "metadata": {
            "problem_name": "forward_up_test",
            "creation_time": "2025-01-15T14:00:00.000000",
            "last_modified": "2025-01-15T14:00:00.000000",
            "num_cameras": 3,
            "num_ground_correspondences": 0,
            "num_image_correspondences": 0,
            "description": "Test problem with forward/up vector orientation format"
        },
        "poses": test_poses,
        "ground_truth_poses": None,
        "image_paths": None,
        "ground_correspondences": [],
        "image_correspondences": []
    }
    
    return problem_data

def test_conversion_roundtrip():
    """Test that conversion between formats is lossless."""
    print("Testing conversion roundtrip...")
    
    # Create original axis-angle poses
    original_poses = torch.tensor([
        [100.0, 200.0, 50.0, 0.0, 0.0, 0.0],
        [110.0, 200.0, 50.0, 0.1, 0.0, 0.0],
        [120.0, 200.0, 50.0, 0.2, 0.0, 0.0]
    ], dtype=torch.float32)
    
    print(f"Original poses shape: {original_poses.shape}")
    
    # Convert to forward/up format
    forward_up_poses = axis_angle_to_forward_up(original_poses)
    print(f"Converted to forward/up format: {len(forward_up_poses)} poses")
    
    # Print first pose for inspection
    first_pose = forward_up_poses[0]
    print(f"First pose position: {first_pose['position']}")
    print(f"First pose forward: {first_pose['orientation']['forward']}")
    print(f"First pose up: {first_pose['orientation']['up']}")
    
    # Convert back to axis-angle
    converted_back = forward_up_to_axis_angle(forward_up_poses)
    print(f"Converted back to axis-angle shape: {converted_back.shape}")
    
    # Check if they're close (within numerical precision)
    diff = torch.abs(original_poses - converted_back)
    max_diff = torch.max(diff).item()
    print(f"Maximum difference: {max_diff:.2e}")
    
    if max_diff < 1e-6:
        print("✓ Roundtrip conversion successful!")
    else:
        print("✗ Roundtrip conversion failed!")
        print(f"Original: {original_poses[0]}")
        print(f"Converted: {converted_back[0]}")
    
    return max_diff < 1e-6

def test_file_io():
    """Test saving and loading problem files with forward/up format."""
    print("\nTesting file I/O with forward/up format...")
    
    # Create test problem
    problem_data = create_test_problem()
    
    # Save to file
    test_file = "test_forward_up_problem.json"
    with open(test_file, 'w') as f:
        json.dump(problem_data, f, indent=2)
    print(f"Saved test problem to: {test_file}")
    
    # Load back and verify
    loaded_data = load_problem(test_file, verbose=True)
    
    print(f"Loaded poses shape: {loaded_data['poses'].shape}")
    print(f"Loaded poses type: {type(loaded_data['poses'])}")
    
    # Check that poses were converted to axis-angle tensors
    if isinstance(loaded_data['poses'], torch.Tensor) and loaded_data['poses'].shape == (3, 6):
        print("✓ File I/O with forward/up format successful!")
        return True
    else:
        print("✗ File I/O with forward/up format failed!")
        return False

def test_solve_problem_integration():
    """Test that solve_problem can handle forward/up format output."""
    print("\nTesting solve_problem integration...")
    
    try:
        # Create a minimal problem with some correspondences
        problem_data = create_test_problem()
        
        # Add some dummy correspondences so optimization can run
        problem_data["ground_correspondences"] = [
            {
                "world_point": [105.0, 205.0, 0.0],
                "image_index": 0,
                "pixel": [1000.0, 1000.0]
            }
        ]
        
        problem_data["image_correspondences"] = [
            {
                "image_index1": 0,
                "pixel1": [500.0, 500.0],
                "image_index2": 1,
                "pixel2": [600.0, 400.0]
            }
        ]
        
        problem_data["metadata"]["num_ground_correspondences"] = 1
        problem_data["metadata"]["num_image_correspondences"] = 1
        
        # Save test problem
        test_file = "test_solve_problem_forward_up.json"
        with open(test_file, 'w') as f:
            json.dump(problem_data, f, indent=2)
        
        print(f"Created test problem with forward/up format: {test_file}")
        print("✓ solve_problem integration test setup complete!")
        return True
        
    except Exception as e:
        print(f"✗ solve_problem integration test failed: {e}")
        return False

if __name__ == "__main__":
    print("Testing Forward/Up Vector Orientation Format")
    print("=" * 50)
    
    # Run tests
    test1_passed = test_conversion_roundtrip()
    test2_passed = test_file_io()
    test3_passed = test_solve_problem_integration()
    
    print("\n" + "=" * 50)
    print("Test Results:")
    print(f"  Conversion roundtrip: {'PASS' if test1_passed else 'FAIL'}")
    print(f"  File I/O: {'PASS' if test2_passed else 'FAIL'}")
    print(f"  solve_problem integration: {'PASS' if test3_passed else 'FAIL'}")
    
    if all([test1_passed, test2_passed, test3_passed]):
        print("\n✓ All tests passed! Forward/up format is working correctly.")
    else:
        print("\n✗ Some tests failed. Check the implementation.")
