# Height-Agnostic Backprojection Feature

## Overview

This feature adds a new diagnostic field `height_agnostic_backprojected_point` to ground correspondences that helps isolate errors caused by incorrect terrain height data (e.g., SRTM interpolation errors).

## Motivation

Ground control points (GCPs) are often extracted from satellite/aerial imagery with known x,y positions but uncertain heights. The height (z coordinate) is typically interpolated from:
- SRTM (Shuttle Radar Topography Mission) data with 30m sampling
- Other digital elevation models (DEMs)
- Terrain models with varying accuracy

These height estimates can be significantly inaccurate, especially in areas with:
- Steep terrain
- Rapid elevation changes
- Interpolation between sparse sample points
- Vegetation or urban structures affecting readings

The `height_agnostic_backprojected_point` field allows you to **separate horizontal positioning errors from vertical (height) errors**, making it possible to diagnose whether observed errors are due to:
1. **Camera pose inaccuracies** (horizontal errors in x,y)
2. **Terrain model inaccuracies** (vertical errors in z)

## How It Works

### The Problem

Traditional error metrics measure the total 3D distance between:
- The true world point (with potentially wrong height)
- The backprojected observation (where the pixel ray intersects a plane)

This conflates two different error sources:
1. Errors in camera position/orientation
2. Errors in the terrain height model

### The Solution

The height-agnostic backprojection finds the **closest point between**:
1. **Pixel observation ray**: Ray from camera through the observed pixel
2. **Vertical ray**: Ray passing through the world point's x,y position (any z)

This gives you a 3D point that represents "where the camera thinks the point is" **without assuming the height is correct**.

### Mathematical Formulation

```
Ray 1 (pixel observation):
  origin = camera_position
  direction = R^T @ normalize([(u - cx) / fx, (v - cy) / fy, 1.0])

Ray 2 (vertical through world x,y):
  origin = [world_point.x, world_point.y, 0]
  direction = [0, 0, 1]  (straight up)

Result = closest_point_between_rays(Ray1, Ray2)
```

The result has the property that:
- If the camera pose is correct and only the height is wrong:
  - `result.x ≈ world_point.x` (small horizontal error)
  - `result.y ≈ world_point.y` (small horizontal error)
  - `result.z ≈ actual_true_height` (reveals the true height as seen by camera)
  - The z-difference shows how wrong the terrain model is

## Usage

### Basic Analysis

```python
import numpy as np
import json

with open('problem.json', 'r') as f:
    data = json.load(f)

for corr in data['ground_correspondences']:
    if 'height_agnostic_backprojected_point' in corr:
        world_pt = np.array(corr['world_point'])
        hab_pt = np.array(corr['height_agnostic_backprojected_point'])
        
        # Horizontal error (camera pose quality)
        horiz_err = np.linalg.norm(world_pt[:2] - hab_pt[:2])
        
        # Height error (terrain model quality)
        height_err = abs(world_pt[2] - hab_pt[2])
        
        print(f"GCP {corr['image_index']}:")
        print(f"  Horizontal error: {horiz_err:.2f} m (pose accuracy)")
        print(f"  Height error: {height_err:.2f} m (terrain model accuracy)")
        print(f"  Terrain height listed: {world_pt[2]:.2f} m")
        print(f"  Actual height observed: {hab_pt[2]:.2f} m")
        print(f"  Height correction needed: {hab_pt[2] - world_pt[2]:.2f} m")
```

### Diagnosing SRTM Issues

```python
import numpy as np

# Collect statistics
horizontal_errors = []
height_errors = []

for corr in data['ground_correspondences']:
    if 'height_agnostic_backprojected_point' in corr:
        world_pt = np.array(corr['world_point'])
        hab_pt = np.array(corr['height_agnostic_backprojected_point'])
        
        horizontal_errors.append(np.linalg.norm(world_pt[:2] - hab_pt[:2]))
        height_errors.append(abs(world_pt[2] - hab_pt[2]))

mean_horiz = np.mean(horizontal_errors)
mean_height = np.mean(height_errors)

print(f"Mean horizontal error: {mean_horiz:.2f} m")
print(f"Mean height error: {mean_height:.2f} m")
print(f"Ratio (height/horizontal): {mean_height/mean_horiz:.1f}x")

if mean_height > 2 * mean_horiz:
    print("\n⚠️  TERRAIN MODEL ISSUES DETECTED")
    print("Height errors are significantly larger than horizontal errors.")
    print("This suggests SRTM/DEM inaccuracies are the primary error source.")
    print("Consider:")
    print("  - Using a higher resolution DEM")
    print("  - Manually measuring heights at GCP locations")
    print("  - Treating heights as unknowns in optimization")
else:
    print("\n✓ CAMERA POSE ISSUES DETECTED")
    print("Horizontal errors are comparable to or larger than height errors.")
    print("This suggests camera position/orientation needs improvement.")
```

### Correcting Heights

Once you identify that heights are wrong, you can extract the corrected heights:

```python
# Extract corrected heights for each GCP
height_corrections = []

for corr in data['ground_correspondences']:
    if 'height_agnostic_backprojected_point' in corr:
        world_pt = corr['world_point']
        hab_pt = corr['height_agnostic_backprojected_point']
        
        correction = {
            'gcp_location': world_pt[:2],
            'original_height': world_pt[2],
            'corrected_height': hab_pt[2],
            'correction': hab_pt[2] - world_pt[2],
            'image_index': corr['image_index']
        }
        height_corrections.append(correction)

# Sort by magnitude of correction
height_corrections.sort(key=lambda x: abs(x['correction']), reverse=True)

print("Top 5 largest height corrections needed:")
for i, hc in enumerate(height_corrections[:5], 1):
    print(f"{i}. Image {hc['image_index']}: {hc['correction']:+.2f} m "
          f"({hc['original_height']:.1f} m → {hc['corrected_height']:.1f} m)")
```

## Example Scenarios

### Scenario 1: Good Pose, Bad Heights

```
World point: [551885.52, 4181338.01, 5.60]
Height-agnostic point: [551885.48, 4181337.95, 8.23]

Horizontal error: 0.07 m  ✓ Excellent
Height error: 2.63 m      ⚠️ Significant

Interpretation: Camera pose is accurate. The terrain model claims 
the height is 5.60m, but the camera observation indicates it should 
be 8.23m. SRTM is off by 2.63 meters at this location.
```

### Scenario 2: Bad Pose, Good Heights

```
World point: [551352.09, 4181186.76, 14.20]
Height-agnostic point: [551348.12, 4181182.34, 14.18]

Horizontal error: 5.82 m   ⚠️ Significant
Height error: 0.02 m       ✓ Excellent

Interpretation: Height is correct (14.20m ≈ 14.18m), but the 
horizontal position is off by ~6 meters. Camera position or 
orientation needs adjustment.
```

### Scenario 3: Both Wrong

```
World point: [551500.00, 4181200.00, 10.00]
Height-agnostic point: [551496.50, 4181197.20, 13.75]

Horizontal error: 4.30 m   ⚠️ Significant
Height error: 3.75 m       ⚠️ Significant

Interpretation: Both camera pose and terrain height have issues.
May need iterative refinement: fix pose → recalculate heights → 
fix pose again.
```

## Field Specification

### Data Type
Array of 3 floating point numbers: `[x, y, z]`

### Properties
- **Always present** after optimization (never None, unlike `backprojected_point`)
- By construction: `x ≈ world_point[0]` and `y ≈ world_point[1]` if horizontal position is accurate
- The `z` value represents the height where the pixel ray passes closest to the vertical line at (x,y)
- Units: meters (same as world coordinates)

### JSON Example
```json
{
  "world_point": [551885.52, 4181338.01, 5.60],
  "image_index": 8,
  "pixel": [4982.82, 341.75],
  "projected_pixel": [4985.31, 342.18],
  "backprojected_point": [551883.15, 4181336.42, 5.60],
  "height_agnostic_backprojected_point": [551885.48, 4181337.95, 8.23]
}
```

## Implementation Details

### Location
- **File**: `solve_problem.py`
- **Function**: `augment_ground_correspondences_with_projections()`
- **Helper**: `closest_point_between_rays()`

### Algorithm
1. Extract camera position and rotation from pose
2. Backproject pixel to ray in world coordinates
3. Create vertical ray at world_point's x,y position
4. Compute closest point between the two rays using geometric method
5. Return the midpoint between the two closest points

### Computation Cost
- Negligible: One ray-ray closest point computation per GCP
- Uses existing `closest_point_between_rays()` function
- Always succeeds (no failure cases like `backprojected_point`)

## Integration

### Automatic Computation
The field is automatically computed and saved when running:
```bash
python solve_problem.py --input problem.json --save-results
```

### Output Location
Saved in the same JSON file as other correspondence data under:
```json
{
  "ground_correspondences": [
    {
      ...,
      "height_agnostic_backprojected_point": [x, y, z]
    }
  ]
}
```

## Comparison with Other Fields

| Field | Purpose | Best For |
|-------|---------|----------|
| `pixel` | Observed pixel location | Ground truth observation |
| `projected_pixel` | Where world point projects | 2D reprojection error |
| `backprojected_point` | Ray intersection at z=height | 3D position error (total) |
| `height_agnostic_backprojected_point` | Ray intersection ignoring height | Separating horizontal vs vertical errors |

## Benefits

1. **Diagnose Error Sources**: Distinguish camera pose errors from terrain model errors
2. **Optimize Workflow**: Know whether to improve poses or heights first
3. **Quality Assessment**: Quantify SRTM/DEM accuracy at GCP locations
4. **Height Correction**: Extract corrected heights from camera observations
5. **Targeted Improvement**: Focus effort where it matters most
6. **Research Insights**: Understand error budgets in photogrammetry

## Limitations

1. **Requires Good Camera Pose**: If camera pose is very wrong, horizontal errors will be large
2. **Assumes Vertical Gravity**: Vertical ray is straight up (no terrain tilt considered)
3. **Single Observation**: Each GCP uses one camera view; multiple views could be triangulated
4. **No Uncertainty Quantification**: Doesn't provide confidence intervals

## Future Enhancements

Potential improvements:
- Multi-view triangulation for height estimation
- Uncertainty/confidence bounds on corrected heights
- Automatic height correction and re-optimization loop
- Terrain tilt correction for sloped surfaces
- Integration with multiple DEM sources

## References

This feature is part of **Data Format Version 1.2**

See also:
- `DATA_FORMAT.md` - Complete format specification
- `PROJECTION_FIELDS_FEATURE.md` - Overview of all projection fields
- `solve_problem.py` - Implementation code

## Version History

- **2025-01-XX**: Initial implementation
  - Added `height_agnostic_backprojected_point` field
  - Automatic computation in optimization workflow
  - Documentation and usage examples

