# Coordinate System Enhancement Summary

## Changes Made

Added comprehensive coordinate system support to the unified data format, enabling proper handling of UTM coordinates and numerical stability with float32 optimization.

## New Features

### 1. Coordinate System Field

Added optional `coordinate_system` object to problem files:

```json
{
  "coordinate_system": {
    "type": "UTM",                  // or "local", "WGS84"
    "utm_zone": 10,                 // 1-60
    "utm_hemisphere": "N",          // "N" or "S"
    "epsg_code": 32610,             // Standard reference code
    "scene_center": [551630.75, 4180999.0, 300.0],
    "notes": "All coordinates relative to scene center"
  }
}
```

**Benefits:**
- **Explicit**: Documents the coordinate reference system
- **Convertible**: Enables transformation to lat/lon
- **Stable**: Scene center solves float32 precision issues
- **Interoperable**: EPSG codes for GIS integration

### 2. Scene Center for Numerical Stability

**The Problem:**
- UTM coordinates ~500,000 m (easting) and ~4,000,000 m (northing)
- Float32 precision: ~7 decimal digits
- At 500,000 m: minimum change ~6 cm
- At 4,000,000 m: minimum change ~50 cm
- **Too coarse for millimeter-precision optimization!**

**The Solution:**
- Store scene center (e.g., [551630.75, 4180999.0, 300.0])
- Express all coordinates as offsets from center
- Poses become: [-500.0, 0.0, 0.0] instead of [551130.75, 4180999.0, 300.0]
- Float32 precision at ±500 m: ~0.06 mm ✓

### 3. Updated Format Specification

`DATA_FORMAT.md` now documents:
- `coordinate_system` field structure
- How to interpret relative vs. absolute coordinates
- Python code examples for conversion
- Usage with pyproj for lat/lon conversion

## Updated Files

### `problem_format.py`

**New Functions:**
- `compute_scene_center(poses)`: Calculate centroid of camera positions
- `convert_to_relative_coordinates(poses, ground_corrs, scene_center)`: Absolute → relative
- `convert_to_absolute_coordinates(poses, ground_corrs, scene_center)`: Relative → absolute

**Updated Functions:**
- `validate_problem_data()`: Validates coordinate_system structure
- `load_problem()`: Returns coordinate_system in result dict
- `save_problem()`: Accepts and saves coordinate_system parameter

### `generate_problem.py`

**New Parameters:**
- `utm_zone`: UTM zone number (1-60)
- `utm_hemisphere`: 'N' or 'S'
- `use_scene_center`: Boolean (default True)

**Behavior:**
- Computes scene center from true poses
- Converts all coordinates to relative (if use_scene_center=True)
- Stores coordinate_system with metadata
- Automatically computes EPSG codes

**Example:**
```python
generate_and_save_problem(
    problem_name="survey",
    utm_zone=10,
    utm_hemisphere='N',
    use_scene_center=True  # ← Key for numerical stability
)
```

### `solve_problem.py`

**Changes:**
- Loads and preserves `coordinate_system` from problem file
- Passes `coordinate_system` when saving optimized results
- No other changes needed - solver automatically handles both formats

**The solver's internal scene center computation is independent** - it always computes its own center from initial poses for optimization stability, regardless of what's in the file.

### `DATA_FORMAT.md`

**New Section:**
- Comprehensive `coordinate_system` field documentation
- Clear explanation of relative vs. absolute coordinates
- Python examples for coordinate conversion
- UTM to lat/lon conversion examples
- Best practices and use cases

## Usage Examples

### Creating a Problem with UTM Coordinates

```python
from generate_problem import generate_and_save_problem

generate_and_save_problem(
    problem_name="aerial_survey",
    num_ground=20,
    num_image_per_pair=50,
    position_noise_std=5.0,
    utm_zone=10,           # Required for UTM
    utm_hemisphere='N',    # Required for UTM
    use_scene_center=True  # Recommended for stability
)
```

### Converting to Lat/Lon

```python
from problem_format import load_problem
from pyproj import Proj, transform
import numpy as np

data = load_problem("problem.json")
coord_sys = data['coordinate_system']

if coord_sys['type'] == 'UTM':
    utm_proj = Proj(proj='utm', zone=coord_sys['utm_zone'], 
                    south=(coord_sys['utm_hemisphere']=='S'))
    latlon_proj = Proj(proj='latlong', datum='WGS84')
    
    # Get absolute coordinates
    scene_center = np.array(coord_sys['scene_center'])
    relative_pos = data['poses'][0][:3].numpy()
    absolute_pos = relative_pos + scene_center
    
    lon, lat = transform(utm_proj, latlon_proj, 
                        absolute_pos[0], absolute_pos[1])
    print(f"Position: {lat:.6f}°N, {lon:.6f}°W")
```

### Converting Existing Data

```python
from problem_format import (load_problem, save_problem, 
                           compute_scene_center, 
                           convert_to_relative_coordinates)

# Load old problem (absolute coordinates)
data = load_problem("old_problem.json")

# Compute and apply scene center
scene_center = compute_scene_center(data['poses'])
poses_rel, ground_rel = convert_to_relative_coordinates(
    data['poses'], 
    data['ground_correspondences'],
    scene_center
)

# Create coordinate system metadata
coord_sys = {
    'type': 'UTM',
    'utm_zone': 10,
    'utm_hemisphere': 'N',
    'epsg_code': 32610,
    'scene_center': scene_center.tolist(),
    'notes': 'Converted to relative coordinates for numerical stability'
}

# Save updated version
save_problem(
    "new_problem.json",
    poses_rel,
    ground_rel,
    data['image_correspondences'],
    data['metadata'],
    ground_truth_poses=...,  # Also convert if present
    coordinate_system=coord_sys
)
```

## Backward Compatibility

**Fully backward compatible:**
- Files without `coordinate_system` load normally
- Coordinates interpreted as absolute if no scene_center
- Validation doesn't require coordinate_system
- Solver works with both formats

**Legacy files:**
```json
{
  "poses": [
    [551130.75, 4180999.0, 300.0, ...],  // Absolute coordinates
    ...
  ]
  // No coordinate_system field - assumed absolute
}
```

**New files:**
```json
{
  "coordinate_system": {
    "scene_center": [551630.75, 4180999.0, 300.0]
  },
  "poses": [
    [-500.0, 0.0, 0.0, ...],  // Relative to scene_center
    ...
  ]
}
```

## Documentation

Three new/updated documents:

1. **`DATA_FORMAT.md`**: Format specification with coordinate_system field
2. **`COORDINATE_SYSTEM_GUIDE.md`**: Comprehensive usage guide
3. **`COORDINATE_SYSTEM_CHANGES.md`**: This summary document

## Testing

To verify the changes:

```python
# Generate a problem with coordinate system
from generate_problem import generate_and_save_problem

generate_and_save_problem(
    problem_name="test_coord_sys",
    utm_zone=10,
    utm_hemisphere='N',
    use_scene_center=True
)

# Load and inspect
from problem_format import load_problem

data = load_problem("problems/test_coord_sys.json")
print("Coordinate system:", data['coordinate_system'])
print("Scene center:", data['coordinate_system']['scene_center'])
print("First pose (relative):", data['poses'][0])

# Run solver
from solve_problem import solve_problem

solve_problem(
    problem_file="problems/test_coord_sys.json",
    max_iters=1000,
    save_results=True
)

# Verify coordinate system preserved
data_after = load_problem("problems/test_coord_sys.json")
assert data_after['coordinate_system'] == data['coordinate_system']
print("✓ Coordinate system preserved through optimization")
```

## Key Benefits

1. **Numerical Stability**: Scene centers solve float32 precision issues
2. **Georeference**: UTM zones enable proper coordinate transformations
3. **Interoperability**: EPSG codes for GIS tool integration
4. **Documentation**: Explicit coordinate system in every file
5. **Flexibility**: Optional field, backward compatible
6. **Automation**: Solver handles everything automatically

## Migration

**No migration required** - system is fully backward compatible.

**To add coordinate system to existing files:**

```bash
# Use the conversion utility (if you create one)
python convert_to_relative_coordinates.py problems/*.json

# Or do it programmatically (see "Converting Existing Data" above)
```

## Recommended Settings

**For all new problems:**
```python
use_scene_center=True  # Always recommended
```

**For georeferenced data:**
```python
utm_zone=<your_zone>        # Look up from GPS data
utm_hemisphere='N' or 'S'   # Based on latitude
use_scene_center=True       # Essential for large UTM values
```

**For synthetic/local data:**
```python
utm_zone=None              # No UTM information
use_scene_center=True      # Still get numerical stability
```

## Summary

The coordinate system enhancement makes the solver production-ready for real-world applications with proper georeference support while maintaining full backward compatibility and solving critical numerical precision issues.

