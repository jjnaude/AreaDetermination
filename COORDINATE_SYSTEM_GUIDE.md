# Coordinate System Guide

This guide explains how the camera pose optimization system handles coordinate systems, UTM zones, and scene centers for numerical stability.

## Overview

The unified data format now supports explicit coordinate system information, including:

1. **Coordinate System Type**: UTM, local, or WGS84
2. **UTM Zone & Hemisphere**: For georeferenced data
3. **Scene Center**: For numerical stability with large coordinates
4. **EPSG Code**: Standard spatial reference system identifier

## Why Scene Centers Matter

### The Float32 Precision Problem

The PyTorch optimization solver uses **float32** (32-bit floating point) for GPU acceleration and memory efficiency. Float32 provides approximately **7 decimal digits** of precision.

**Problem with UTM Coordinates:**

UTM coordinates are typically very large:
- **Easting**: ~200,000 to ~800,000 meters
- **Northing**: ~0 to ~10,000,000 meters

At these magnitudes, float32 precision cannot represent small changes:
- At 500,000 m: minimum representable change is ~0.06 m (6 cm)
- At 4,000,000 m: minimum representable change is ~0.5 m (50 cm)

This is insufficient for precise camera pose optimization where we need millimeter-level precision!

**Solution: Scene Center Offsets**

By storing a scene center and expressing all coordinates as offsets:
- Scene center: [551,630.75, 4,180,999.0, 300.0] (stored in float64/JSON)
- Camera positions: [-500.0, 0.0, 0.0], [-400.0, 0.0, 0.0], etc.

Now float32 can represent changes down to ~0.00006 m (0.06 mm) since we're working with small offsets (±500 m range).

## File Format

### With UTM Zone and Scene Center

```json
{
  "format_version": "1.0",
  "coordinate_system": {
    "type": "UTM",
    "utm_zone": 10,
    "utm_hemisphere": "N",
    "epsg_code": 32610,
    "scene_center": [551630.75, 4180999.0, 300.0],
    "notes": "Coordinates are relative to scene center for numerical stability"
  },
  "poses": [
    [-500.0, 0.0, 0.0, 1.76, 1.76, 0.73],   // Absolute: [551130.75, 4180999.0, 300.0]
    [-400.0, 0.0, 0.0, 1.80, 1.69, 0.72]    // Absolute: [551230.75, 4180999.0, 300.0]
  ],
  "ground_correspondences": [
    {
      "world_point": [254.77, 339.01, 5.60],  // Relative to scene center
      "image_index": 0,
      "pixel": [4982.82, 341.75]
    }
  ]
}
```

### Converting to Absolute Coordinates

```python
from problem_format import load_problem
import numpy as np

# Load problem
data = load_problem("problem.json")

# Get coordinate system
coord_sys = data['coordinate_system']
scene_center = np.array(coord_sys['scene_center'])

# Convert relative poses to absolute
relative_poses = data['poses']  # torch.Tensor [N, 6]
absolute_poses = relative_poses.clone()
absolute_poses[:, :3] += torch.tensor(scene_center, dtype=absolute_poses.dtype)

# Convert relative ground points to absolute
for corr in data['ground_correspondences']:
    relative_point = np.array(corr['world_point'])
    absolute_point = relative_point + scene_center
    print(f"Absolute coordinates: {absolute_point}")
```

### Converting to Lat/Lon

```python
# Requires pyproj: pip install pyproj
from pyproj import Proj, transform

coord_sys = data['coordinate_system']
if coord_sys['type'] == 'UTM':
    # Create UTM projection
    utm_zone = coord_sys['utm_zone']
    is_south = (coord_sys['utm_hemisphere'] == 'S')
    proj_utm = Proj(proj='utm', zone=utm_zone, south=is_south, datum='WGS84')
    proj_latlon = Proj(proj='latlong', datum='WGS84')
    
    # Convert absolute coordinates to lat/lon
    scene_center = np.array(coord_sys['scene_center'])
    relative_pose = data['poses'][0][:3].numpy()
    absolute_pose = relative_pose + scene_center
    
    lon, lat = transform(proj_utm, proj_latlon, absolute_pose[0], absolute_pose[1])
    print(f"Latitude: {lat:.6f}°, Longitude: {lon:.6f}°")
```

## Generating Problems with Coordinate Systems

### Example 1: With UTM and Scene Center

```python
from generate_problem import generate_and_save_problem

generate_and_save_problem(
    problem_name="aerial_survey_utm",
    num_ground=20,
    num_image_per_pair=50,
    position_noise_std=5.0,
    utm_zone=10,           # UTM Zone 10
    utm_hemisphere='N',    # Northern hemisphere
    use_scene_center=True  # Store as relative coordinates
)
```

This creates a problem with:
- All coordinates relative to computed scene center
- UTM Zone 10N metadata
- EPSG:32610 (automatically computed)

### Example 2: Local Coordinate System

```python
generate_and_save_problem(
    problem_name="local_coordinates",
    num_ground=10,
    num_image_per_pair=20,
    position_noise_std=2.0,
    utm_zone=None,         # No UTM information
    use_scene_center=True  # Still use scene center for stability
)
```

This creates a problem with:
- Type: "local" (no UTM info)
- Scene center computed from data
- Coordinates stored as offsets

### Example 3: Absolute Coordinates (Legacy)

```python
generate_and_save_problem(
    problem_name="absolute_coords",
    num_ground=10,
    num_image_per_pair=20,
    position_noise_std=2.0,
    utm_zone=None,
    use_scene_center=False  # No scene center, absolute coordinates
)
```

This creates a problem with:
- No coordinate_system field (or minimal info)
- Coordinates stored as absolute values
- Less numerically stable for large coordinates

## Solver Behavior

The solver **automatically handles** both coordinate representations:

```python
from solve_problem import solve_problem

# Works with both relative and absolute coordinates
solve_problem(
    problem_file="problem.json",  # Can have scene_center or not
    optimiser_type='adam',
    max_iters=10000,
    save_results=True
)
```

**What the solver does:**

1. **Loads** problem with coordinate_system info
2. **Optimizes** using the coordinates as stored (relative or absolute)
3. **Saves** results preserving the coordinate_system
4. The solver's internal scene center computation is **independent** of the file's scene center

**Note:** The solver internally computes its own scene center from the initial poses for numerical stability during optimization. This is separate from (and in addition to) any scene center stored in the file.

## Coordinate System Utilities

### Computing Scene Center

```python
from problem_format import compute_scene_center
import torch

poses = torch.tensor([
    [551130.75, 4180999.0, 300.0, 1.76, 1.76, 0.73],
    [551230.75, 4180999.0, 300.0, 1.80, 1.69, 0.72],
    [551330.75, 4180999.0, 300.0, 1.69, 1.78, 0.76]
])

scene_center = compute_scene_center(poses)
# Returns: [551230.75, 4180999.0, 300.0] (mean of positions)
```

### Converting Between Coordinate Systems

```python
from problem_format import convert_to_relative_coordinates, convert_to_absolute_coordinates
import numpy as np

# Scene center
scene_center = np.array([551630.75, 4180999.0, 300.0])

# Convert to relative
relative_poses, relative_ground_corrs = convert_to_relative_coordinates(
    poses=absolute_poses,
    ground_correspondences=absolute_ground_corrs,
    scene_center=scene_center
)

# Convert back to absolute
absolute_poses, absolute_ground_corrs = convert_to_absolute_coordinates(
    poses=relative_poses,
    ground_correspondences=relative_ground_corrs,
    scene_center=scene_center
)
```

## Best Practices

### For Synthetic Data

```python
# Use scene center for numerical stability
generate_and_save_problem(
    problem_name="synthetic",
    use_scene_center=True,
    utm_zone=10,  # If simulating real-world UTM coordinates
    utm_hemisphere='N'
)
```

### For Real-World Data

```python
# Determine UTM zone from your GPS coordinates
# For example, San Francisco is UTM Zone 10N

generate_and_save_problem(
    problem_name="real_survey",
    use_scene_center=True,      # Essential for large UTM coordinates!
    utm_zone=10,                # From GPS data
    utm_hemisphere='N'          # From GPS data
)
```

### For Data Sharing

When sharing data:
1. **Always include** `coordinate_system` with full metadata
2. **Use scene_center** to keep file coordinates small and portable
3. **Document** the coordinate system in metadata.notes
4. **Include EPSG code** for GIS interoperability

Example:
```json
"coordinate_system": {
  "type": "UTM",
  "utm_zone": 10,
  "utm_hemisphere": "N",
  "epsg_code": 32610,
  "scene_center": [551630.75, 4180999.0, 300.0],
  "notes": "WGS84 datum, NAD83 ellipsoid. Scene center computed from survey area centroid. All coordinates in file are offsets from scene center."
}
```

## Troubleshooting

### Problem: Large coordinate values causing precision loss

**Symptoms:**
- Optimizer makes no progress
- Position changes are quantized/jumpy
- Loss plateaus immediately

**Solution:**
```python
# Regenerate problem with scene center
generate_and_save_problem(
    ...,
    use_scene_center=True  # This is the fix!
)
```

### Problem: Don't know UTM zone

**Option 1: Look it up**
- Use online tools: https://mangomap.com/robertyoung/maps/69585/what-utm-zone-am-i-in-
- Or compute from longitude: `zone = int((lon + 180) / 6) + 1`

**Option 2: Use local coordinate system**
```python
generate_and_save_problem(
    ...,
    utm_zone=None,         # No UTM information
    use_scene_center=True  # Still get numerical stability
)
```

### Problem: Converting existing data

```python
from problem_format import load_problem, save_problem, compute_scene_center, convert_to_relative_coordinates

# Load existing problem (absolute coordinates)
data = load_problem("old_problem.json")

# Compute scene center
scene_center = compute_scene_center(data['poses'])

# Convert to relative
poses_rel, ground_corrs_rel = convert_to_relative_coordinates(
    data['poses'],
    data['ground_correspondences'],
    scene_center
)

if data['ground_truth_poses'] is not None:
    truth_rel, _ = convert_to_relative_coordinates(
        data['ground_truth_poses'], [], scene_center
    )
else:
    truth_rel = None

# Create coordinate system
coord_sys = {
    'type': 'UTM',
    'utm_zone': 10,  # Your UTM zone
    'utm_hemisphere': 'N',
    'scene_center': scene_center.tolist(),
    'notes': 'Converted from absolute to relative coordinates'
}

# Save new version
save_problem(
    "new_problem.json",
    poses_rel,
    ground_corrs_rel,
    data['image_correspondences'],
    data['metadata'],
    ground_truth_poses=truth_rel,
    coordinate_system=coord_sys
)
```

## Summary

- **Scene centers** solve float32 precision issues with large UTM coordinates
- **UTM zones** enable conversion to lat/lon for mapping
- **EPSG codes** provide standard GIS integration
- **Relative coordinates** are stored in file, but represent absolute positions
- The solver **automatically handles** both formats
- Use `use_scene_center=True` for numerical stability in production

For most use cases, simply set `use_scene_center=True` when generating problems!

