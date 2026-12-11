# Projection and Backprojection Fields Feature

## Overview

This feature adds optional diagnostic fields to ground correspondences that provide valuable insights into camera pose accuracy and reprojection errors.

## New Fields

### 1. `projected_pixel` (array[2])

**Purpose:** Shows where the 3D world point projects to in the image given the current camera pose.

**Computation:**
```
projected_pixel = project(world_point, current_camera_pose)
```

**Use Cases:**
- Visualize reprojection error directly
- Compare observed pixel with where it "should" be
- Quality control for camera pose estimation
- Debugging correspondence errors

**Example:**
```json
{
  "world_point": [551885.52, 4181338.01, 5.60],
  "pixel": [4982.82, 341.75],
  "projected_pixel": [4985.31, 342.18]
}
```

In this example, the reprojection error is:
```
error = sqrt((4985.31 - 4982.82)² + (342.18 - 341.75)²) = 2.54 pixels
```

### 2. `backprojected_point` (array[3])

**Purpose:** Shows the 3D position where the pixel observation ray intersects the horizontal plane at the world point's height.

**Computation:**
```
1. Create ray from camera center through pixel
2. Intersect ray with plane at z = world_point[2]
3. Return intersection point
```

**Use Cases:**
- Analyze 3D positioning errors
- Visualize where the camera "thinks" the point is
- Understand impact of pose errors on triangulation
- Quality control for height consistency

**Example:**
```json
{
  "world_point": [551885.52, 4181338.01, 5.60],
  "pixel": [4982.82, 341.75],
  "backprojected_point": [551883.15, 4181336.42, 5.60]
}
```

In this example, the 3D position error is:
```
error = sqrt((551883.15 - 551885.52)² + (4181336.42 - 4181338.01)²) = 2.84 meters
```

### 3. `height_agnostic_backprojected_point` (array[3])

**Purpose:** Shows the 3D position of the closest point between the pixel observation ray and a vertical ray through the world point's x,y position. This isolates errors caused by incorrect terrain height data.

**Computation:**
```
1. Create pixel ray from camera center through pixel
2. Create vertical ray at x=world_point[0], y=world_point[1] (any z)
3. Find closest point between the two rays
4. Return the midpoint between the closest points
```

**Use Cases:**
- Isolate errors caused by incorrect terrain height (SRTM interpolation errors)
- Separate horizontal positioning errors from vertical errors
- Identify if x,y position is correct but z (height) is wrong
- Diagnose issues with terrain model accuracy

**Example:**
```json
{
  "world_point": [551885.52, 4181338.01, 5.60],
  "pixel": [4982.82, 341.75],
  "height_agnostic_backprojected_point": [551885.48, 4181337.95, 8.23]
}
```

In this example:
- Horizontal error: `sqrt((551885.48 - 551885.52)² + (4181337.95 - 4181338.01)²) = 0.07 meters` (very small!)
- Height error: `|8.23 - 5.60| = 2.63 meters` (significant)
- This suggests the horizontal position is accurate but the terrain height is wrong by ~2.6 meters

## Implementation

### Core Functions

#### `backproject_pixel_to_height_plane()`
Located in `solve_problem.py`, this function:
- Takes a pixel coordinate and camera pose
- Computes the ray from camera through pixel
- Intersects ray with horizontal plane at specified height
- Returns 3D intersection point or None if invalid

#### `augment_ground_correspondences_with_projections()`
Located in `solve_problem.py`, this function:
- Iterates through all ground correspondences
- Computes `projected_pixel` for each using current pose
- Computes `backprojected_point` for each using current pose
- Computes `height_agnostic_backprojected_point` for each using current pose and `closest_point_between_rays()`
- Returns augmented correspondence list

### Integration

The fields are automatically computed and saved when:
1. Running optimization with `solve_problem.py`
2. The `save_results` parameter is True (default)

The augmentation happens just before saving:
```python
# Augment ground correspondences with projection and backprojection information
augmented_ground_corrs = augment_ground_correspondences_with_projections(
    ground_corrs, recovered_poses, fx, fy, cx, cy
)

# Save with augmented correspondences
save_problem_with_both_formats(
    ...
    ground_correspondences=augmented_ground_corrs,
    ...
)
```

## Usage Examples

### Computing Reprojection Errors

```python
import numpy as np
import json

# Load problem file
with open('problem.json', 'r') as f:
    data = json.load(f)

# Extract reprojection errors
reprojection_errors = []
for corr in data['ground_correspondences']:
    if 'projected_pixel' in corr:
        observed = np.array(corr['pixel'])
        projected = np.array(corr['projected_pixel'])
        error = np.linalg.norm(projected - observed)
        reprojection_errors.append(error)
        print(f"Camera {corr['image_index']}: {error:.2f} pixels")

# Statistics
print(f"\nReprojection Error Statistics:")
print(f"  Mean: {np.mean(reprojection_errors):.2f} pixels")
print(f"  Median: {np.median(reprojection_errors):.2f} pixels")
print(f"  Max: {np.max(reprojection_errors):.2f} pixels")
```

### Computing 3D Position Errors

```python
import numpy as np
import json

# Load problem file
with open('problem.json', 'r') as f:
    data = json.load(f)

# Extract 3D position errors
position_errors = []
for corr in data['ground_correspondences']:
    if 'backprojected_point' in corr:
        true_3d = np.array(corr['world_point'])
        observed_3d = np.array(corr['backprojected_point'])
        error = np.linalg.norm(true_3d - observed_3d)
        position_errors.append(error)
        print(f"GCP at {true_3d[:2]}: {error:.2f} meters")

# Statistics
print(f"\n3D Position Error Statistics:")
print(f"  Mean: {np.mean(position_errors):.2f} meters")
print(f"  Median: {np.median(position_errors):.2f} meters")
print(f"  Max: {np.max(position_errors):.2f} meters")
```

### Analyzing Height Errors (Terrain Model Issues)

```python
import numpy as np
import json

# Load problem file
with open('problem.json', 'r') as f:
    data = json.load(f)

# Extract height-agnostic errors to identify terrain height issues
horizontal_errors = []
height_errors = []
total_errors = []

for corr in data['ground_correspondences']:
    if 'height_agnostic_backprojected_point' in corr:
        true_3d = np.array(corr['world_point'])
        hab_point = np.array(corr['height_agnostic_backprojected_point'])
        
        # Horizontal (x,y) error - should be small if pose is good
        horiz_err = np.linalg.norm(true_3d[:2] - hab_point[:2])
        horizontal_errors.append(horiz_err)
        
        # Height (z) error - indicates terrain model accuracy
        height_err = abs(true_3d[2] - hab_point[2])
        height_errors.append(height_err)
        
        # Total error
        total_err = np.linalg.norm(true_3d - hab_point)
        total_errors.append(total_err)
        
        print(f"GCP {corr['image_index']}: H={horiz_err:.2f}m, Z={height_err:.2f}m, Total={total_err:.2f}m")

# Statistics
print(f"\nHorizontal Error Statistics (camera pose accuracy):")
print(f"  Mean: {np.mean(horizontal_errors):.2f} meters")
print(f"  Median: {np.median(horizontal_errors):.2f} meters")
print(f"  Max: {np.max(horizontal_errors):.2f} meters")

print(f"\nHeight Error Statistics (terrain model accuracy):")
print(f"  Mean: {np.mean(height_errors):.2f} meters")
print(f"  Median: {np.median(height_errors):.2f} meters")
print(f"  Max: {np.max(height_errors):.2f} meters")

# Diagnostic
if np.mean(height_errors) > 2 * np.mean(horizontal_errors):
    print(f"\n⚠️  Height errors are significantly larger than horizontal errors.")
    print(f"   This suggests terrain model (SRTM) inaccuracies are a major error source.")
```

### Visualizing Errors

```python
import matplotlib.pyplot as plt
import numpy as np
import json

# Load problem file
with open('problem.json', 'r') as f:
    data = json.load(f)

# Extract errors
reprojection_errors = []
position_errors = []

for corr in data['ground_correspondences']:
    if 'projected_pixel' in corr:
        observed = np.array(corr['pixel'])
        projected = np.array(corr['projected_pixel'])
        reprojection_errors.append(np.linalg.norm(projected - observed))
    
    if 'backprojected_point' in corr:
        true_3d = np.array(corr['world_point'])
        observed_3d = np.array(corr['backprojected_point'])
        position_errors.append(np.linalg.norm(true_3d - observed_3d))

# Create visualization
fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 5))

# Reprojection errors
ax1.hist(reprojection_errors, bins=20, color='blue', alpha=0.7, edgecolor='black')
ax1.axvline(np.mean(reprojection_errors), color='red', linestyle='--', 
            label=f'Mean: {np.mean(reprojection_errors):.2f} px')
ax1.set_xlabel('Reprojection Error (pixels)', fontsize=12)
ax1.set_ylabel('Count', fontsize=12)
ax1.set_title('Reprojection Error Distribution', fontsize=14)
ax1.legend()
ax1.grid(True, alpha=0.3)

# 3D position errors
ax2.hist(position_errors, bins=20, color='green', alpha=0.7, edgecolor='black')
ax2.axvline(np.mean(position_errors), color='red', linestyle='--',
            label=f'Mean: {np.mean(position_errors):.2f} m')
ax2.set_xlabel('3D Position Error (meters)', fontsize=12)
ax2.set_ylabel('Count', fontsize=12)
ax2.set_title('3D Position Error Distribution', fontsize=14)
ax2.legend()
ax2.grid(True, alpha=0.3)

plt.tight_layout()
plt.savefig('error_analysis.png', dpi=150)
plt.show()

print(f"\nReprojection Errors: mean={np.mean(reprojection_errors):.2f} px, "
      f"median={np.median(reprojection_errors):.2f} px, "
      f"max={np.max(reprojection_errors):.2f} px")
print(f"Position Errors: mean={np.mean(position_errors):.2f} m, "
      f"median={np.median(position_errors):.2f} m, "
      f"max={np.max(position_errors):.2f} m")
```

### Visualizing Spatial Distribution

```python
import matplotlib.pyplot as plt
import numpy as np
import json

# Load problem file
with open('problem.json', 'r') as f:
    data = json.load(f)

# Extract positions and errors
true_positions = []
backprojected_positions = []
errors = []

for corr in data['ground_correspondences']:
    if 'backprojected_point' in corr:
        true_3d = np.array(corr['world_point'])
        observed_3d = np.array(corr['backprojected_point'])
        true_positions.append(true_3d[:2])
        backprojected_positions.append(observed_3d[:2])
        errors.append(np.linalg.norm(true_3d - observed_3d))

true_positions = np.array(true_positions)
backprojected_positions = np.array(backprojected_positions)
errors = np.array(errors)

# Create spatial plot
fig, ax = plt.subplots(figsize=(12, 10))

# Plot true positions
ax.scatter(true_positions[:, 0], true_positions[:, 1], 
          c='blue', s=100, marker='o', label='True Positions', zorder=3)

# Plot backprojected positions with color indicating error
scatter = ax.scatter(backprojected_positions[:, 0], backprojected_positions[:, 1],
                    c=errors, s=100, marker='x', cmap='Reds', 
                    label='Backprojected Positions', zorder=3)

# Draw lines connecting true and backprojected
for i in range(len(true_positions)):
    ax.plot([true_positions[i, 0], backprojected_positions[i, 0]],
           [true_positions[i, 1], backprojected_positions[i, 1]],
           'k--', alpha=0.3, linewidth=1)

ax.set_xlabel('Easting (m)', fontsize=12)
ax.set_ylabel('Northing (m)', fontsize=12)
ax.set_title('Ground Control Point Errors - Spatial Distribution', fontsize=14)
ax.legend()
ax.axis('equal')
ax.grid(True, alpha=0.3)

# Add colorbar
cbar = plt.colorbar(scatter, ax=ax)
cbar.set_label('3D Position Error (m)', fontsize=12)

plt.tight_layout()
plt.savefig('spatial_error_distribution.png', dpi=150)
plt.show()
```

## Benefits

1. **Direct Error Visualization:** See reprojection errors without manual computation
2. **3D Error Analysis:** Understand impact of pose errors on 3D positioning
3. **Terrain Model Error Isolation:** Separate horizontal positioning errors from terrain height errors
4. **SRTM Accuracy Diagnosis:** Identify when terrain model inaccuracies are the primary error source
5. **Quality Control:** Quickly identify problematic correspondences or camera poses
6. **Debugging:** Diagnose issues in the optimization process
7. **Validation:** Verify that optimized poses produce reasonable results
8. **Backwards Compatible:** Optional fields don't break existing code

## Technical Details

### Projection Computation

The `projected_pixel` is computed using the standard pinhole camera projection:

```
1. Transform world point to camera coordinates:
   p_cam = R @ (p_world - camera_position)

2. Project to normalized image plane:
   x_norm = p_cam.x / p_cam.z
   y_norm = p_cam.y / p_cam.z

3. Apply intrinsic parameters:
   u = fx * x_norm + cx
   v = fy * y_norm + cy
```

### Backprojection Computation

The `backprojected_point` is computed by ray-plane intersection:

```
1. Convert pixel to ray in camera coordinates:
   ray_cam = [(u - cx) / fx, (v - cy) / fy, 1.0]

2. Transform ray to world coordinates:
   ray_world = R^T @ ray_cam

3. Intersect with horizontal plane z = target_height:
   t = (target_height - camera_position.z) / ray_world.z
   point_3d = camera_position + t * ray_world
```

### Height-Agnostic Backprojection Computation

The `height_agnostic_backprojected_point` is computed by finding the closest point between two 3D rays:

```
Ray 1 (pixel observation ray):
  origin = camera_position
  direction = R^T @ [(u - cx) / fx, (v - cy) / fy, 1.0]

Ray 2 (vertical ray through world point's x,y):
  origin = [world_point.x, world_point.y, 0]
  direction = [0, 0, 1]

Closest point computation:
  1. Compute d1 = direction1, d2 = direction2
  2. Compute cross = d1 × d2
  3. If cross is near zero, rays are parallel: return midpoint of origins
  4. Otherwise, solve for parameters t1, t2 that minimize distance
  5. Compute p1 = origin1 + t1 * d1
  6. Compute p2 = origin2 + t2 * d2
  7. Return midpoint: (p1 + p2) / 2
```

This uses the existing `closest_point_between_rays()` function in `solve_problem.py`.

### Error Cases

The backprojection can fail in two cases:
1. Ray is parallel to plane (ray_world.z ≈ 0): Returns None
2. Intersection is behind camera (t < 0): Returns None

In both cases, the `backprojected_point` field is omitted from the output.

The `height_agnostic_backprojected_point` is always computed and never fails (even parallel rays return a valid midpoint).

## Data Format Version

This feature is part of **Data Format Version 1.2**

See `DATA_FORMAT.md` for complete specification.

## Files Modified

1. **DATA_FORMAT.md**
   - Added field descriptions for `projected_pixel` and `backprojected_point`
   - Added usage examples
   - Updated validation rules
   - Updated version history

2. **solve_problem.py**
   - Added `backproject_pixel_to_height_plane()` function
   - Added `augment_ground_correspondences_with_projections()` function
   - Integrated augmentation into save workflow

## Future Enhancements

Potential future additions:
- Similar fields for image correspondences (triangulated points, epipolar distances)
- Uncertainty estimates for projected/backprojected positions
- Confidence scores based on geometry
- Automatic outlier detection using these metrics

