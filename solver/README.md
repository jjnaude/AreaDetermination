# Camera Pose Optimization Solver

PyTorch-based optimization solver for camera pose estimation using ground control points and image correspondences.

## Overview

This module provides a robust optimizer for refining camera poses (positions and orientations) using:

- **Ground Control Points (GCPs)**: Known 3D world coordinates matched to image pixels
- **Image Correspondences**: Feature matches between overlapping images
- **Geometric Constraints**: Epipolar geometry and coplanarity constraints
- **Smoothness Priors**: Constant velocity assumption for trajectory smoothness

## Components

### `camera_pose_optimiser.py`

Main optimization module containing:

- **`CameraPoseOptimiser`**: Main optimizer class
  - Supports Adam and L-BFGS optimizers
  - GPU acceleration (CUDA) when available
  - Handles large UTM coordinates via origin translation
  - Parameter scaling for balanced optimization
  - Batch-optimized loss computation

- **Loss Functions**:
  - `pose_position_loss`: Position prior (regularization)
  - `pose_orientation_loss`: Orientation prior (regularization)
  - `ground_correspondence_loss`: GCP reprojection error
  - `image_coplanarity_loss`: Epipolar/coplanarity constraint
  - `constant_velocity_loss`: Trajectory smoothness

- **Utilities**:
  - `axis_angle_to_matrix`: Rodrigues' formula for rotations
  - `project_point`: 3D to 2D projection
  - `get_intrinsics`: Load camera parameters from `.env`

### `camera_pose_optimiser_backup.py`

Backup of previous solver version for reference.

### `__init__.py`

Module exports for easy importing.

## Usage

### Basic Usage

```python
from solver import CameraPoseOptimiser, get_intrinsics
import torch

# Initial pose estimates [N, 6]: [x, y, z, rx, ry, rz]
init_poses = torch.randn(10, 6)

# Correspondences
ground_corrs = [
    {"world_point": [x, y, z], "image_index": i, "pixel": [u, v]},
    ...
]

image_corrs = [
    {"image_index1": i, "pixel1": [u1, v1], 
     "image_index2": j, "pixel2": [u2, v2]},
    ...
]

# Create optimizer
optimiser = CameraPoseOptimiser(
    init_poses=init_poses,
    ground_corrs=ground_corrs,
    img_corrs=image_corrs,
    optimiser_type='adam',
    lr=1e-2,
    pose_position_weight=1.0,
    pose_orientation_weight=1.0,
    ground_corr_weight=1.0,
    img_corr_weight=1e6,
    constant_velocity_weight=1e3,
    max_iters=10000
)

# Run optimization
recovered_poses, losses = optimiser.optimise()
```

### Weight Tuning Guidelines

**Position/Orientation Prior Weights** (`pose_position_weight`, `pose_orientation_weight`):
- Default: 1.0 each
- Higher → stays closer to initial estimates
- Lower → allows more deviation
- Use when initial estimates are reliable (e.g., from GPS)

**Ground Correspondence Weight** (`ground_corr_weight`):
- Default: 1.0
- Normalized per correspondence
- Higher → prioritizes GCP accuracy
- Use when GCPs are highly accurate

**Image Correspondence Weight** (`img_corr_weight`):
- Typical range: 1e5 to 1e7
- Normalized per correspondence
- Higher → enforces stricter epipolar constraints
- Critical for relative pose accuracy between adjacent views

**Constant Velocity Weight** (`constant_velocity_weight`):
- Typical range: 1e2 to 1e4
- Enforces linear trajectory
- Higher → smoother trajectory
- Lower → allows more trajectory variation
- Useful for aerial surveys with steady flight paths

### Iterative Optimization Strategy

For best results, use multiple optimization passes:

1. **Coarse Optimization** (5-10k iterations)
   - Higher learning rate (0.01-0.02)
   - Lower image weight (1e5)
   - Moderate velocity weight (1e3)
   - Goal: Get into the right basin of attraction

2. **Refinement** (5-10k iterations)
   - Lower learning rate (0.005-0.01)
   - Higher image weight (1e6-1e7)
   - Higher velocity weight (1e3-1e4)
   - Goal: Fine-tune relative poses

3. **Final Polish** (500-1000 iterations)
   - L-BFGS optimizer
   - Same weights as refinement
   - Goal: Find local minimum precisely

See `example_iterative_optimization.py` for a complete example.

## Camera Intrinsics

Camera parameters are loaded from a `.env` file in the project root:

```
FOCAL_LENGTH=0.035          # meters
SENSOR_WIDTH=0.036          # meters
SENSOR_HEIGHT=0.024         # meters
IMAGE_WIDTH=9504            # pixels
IMAGE_HEIGHT=6336           # pixels
PRINCIPAL_POINT_X=4752.0    # pixels (image center)
PRINCIPAL_POINT_Y=3168.0    # pixels (image center)
```

## Coordinate Systems

### World Coordinates
- Typically UTM (Universal Transverse Mercator)
- Units: meters
- X: Easting, Y: Northing, Z: Altitude

### Camera Coordinates
- Origin at camera center
- Z-axis along optical axis
- X-axis to the right, Y-axis down (standard computer vision convention)

### Rotations
- Axis-angle representation (rotation vector)
- Direction: rotation axis
- Magnitude: rotation angle (radians)
- Converts to rotation matrix via Rodrigues' formula

## Optimization Details

### Numerical Stability

The optimizer includes several features for numerical stability:

1. **Position Origin Translation**: Subtracts mean position to work in relative coordinates, avoiding float32 precision issues with large UTM coordinates (~500,000 m).

2. **Parameter Scaling**: Scales positions and orientations to similar magnitudes for balanced optimization.

3. **Batch Operations**: Processes correspondences in batches per camera for efficiency.

4. **Gradient Monitoring**: Early iterations log gradient norms to detect issues.

### GPU Acceleration

The optimizer automatically uses CUDA if available:
- Significantly faster for large problems (>100 correspondences)
- Falls back to CPU if CUDA unavailable
- All tensors automatically moved to appropriate device

### Loss Normalization

Losses are normalized by the number of correspondences to keep gradients reasonable and weights interpretable across different problem sizes.

## Debugging

Enable debug output by checking early iterations:
- Gradient norms are printed for first 3 iterations
- Position changes are tracked
- Loss components are broken down

## References

### Epipolar Geometry
- Multiple View Geometry in Computer Vision (Hartley & Zisserman)
- Sections on fundamental matrices and essential matrices

### Optimization
- Adam: "Adam: A Method for Stochastic Optimization" (Kingma & Ba, 2014)
- L-BFGS: Limited-memory BFGS for large-scale optimization

### Structure from Motion
- Classic bundle adjustment problem
- This solver is a simplified version focusing on camera pose only

