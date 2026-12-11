# Complete Data Format Update Summary

This document summarizes all enhancements made to the camera pose optimization data format, creating a production-ready system with proper georeference support, numerical stability, and optimized matching workflows.

## Overview of Changes

Three major enhancements were implemented:

1. **Unified Input/Output Format** - Single file serves as both input and output
2. **Coordinate System Support** - UTM zones, scene centers, and lat/lon conversion
3. **Overlapping Pairs** - Optimize feature matching by specifying which images overlap

## Change 1: Unified Format

### Before
- Separate input (`problem.json`) and output (`problem_results.json`) files
- Fixed field names (`true_poses`, `nominal_poses`)
- No iteration support

### After
- Single file format for both input and output
- Flexible field names (`poses`, `ground_truth_poses`)
- Optimization history tracking
- Iterative refinement enabled

### Key Files
- `problem_format.py` - Core format handling
- `DATA_FORMAT.md` - Complete specification (600+ lines)
- `UNIFIED_FORMAT_MIGRATION.md` - Migration guide
- `convert_to_unified_format.py` - Batch conversion tool
- `example_iterative_optimization.py` - Multi-pass optimization example

## Change 2: Coordinate System Support

### Added Features

**UTM Zone & Hemisphere:**
- Store UTM zone (1-60) and hemisphere ('N' or 'S')
- Enable conversion to latitude/longitude
- Include EPSG codes for GIS interoperability

**Scene Center for Numerical Stability:**
- Store absolute scene center in `coordinate_system.scene_center`
- Express all coordinates as offsets from scene center
- Solves float32 precision issues with large UTM coordinates

**The Float32 Problem:**
- UTM coordinates: ~500,000m easting, ~4,000,000m northing
- Float32 at 500,000m: precision ~6 cm
- Float32 at ±500m (with scene center): precision ~0.06 mm ✓

### Data Structure

```json
{
  "coordinate_system": {
    "type": "UTM",
    "utm_zone": 10,
    "utm_hemisphere": "N",
    "epsg_code": 32610,
    "scene_center": [551630.75, 4180999.0, 300.0],
    "notes": "All coordinates relative to scene center"
  },
  "poses": [
    [-500.0, 0.0, 0.0, ...],  // Offset from scene_center
    [-400.0, 0.0, 0.0, ...]
  ],
  "ground_correspondences": [
    {
      "world_point": [254.77, 339.01, 5.60],  // Offset from scene_center
      ...
    }
  ]
}
```

### Key Functions

**`problem_format.py`:**
- `compute_scene_center(poses)` - Calculate centroid
- `convert_to_relative_coordinates(poses, ground_corrs, scene_center)` - Absolute → relative
- `convert_to_absolute_coordinates(poses, ground_corrs, scene_center)` - Relative → absolute

**`generate_problem.py`:**
- New parameters: `utm_zone`, `utm_hemisphere`, `use_scene_center`
- Automatically computes scene center and converts coordinates
- Computes EPSG codes

### Key Files
- `COORDINATE_SYSTEM_GUIDE.md` - Comprehensive usage guide
- `COORDINATE_SYSTEM_CHANGES.md` - Technical summary

## Change 3: Overlapping Pairs

### Purpose

Optimize feature matching by specifying which image pairs overlap, avoiding expensive matching on non-overlapping pairs.

### Performance Impact

**Complexity Reduction:**
- Without: O(N²) - match all pairs
- With: O(N·k) - match only overlapping pairs (k ≈ 3-8)

**Real Numbers:**
- 100 images: 4,950 → 250 pairs (**20x speedup**)
- With LoFTR at 2s/pair: 2.75 hours → 8.3 minutes

### Data Structure

```json
{
  "overlapping_pairs": [
    [0, 1],   // Image 0 overlaps with image 1
    [1, 2],   // Image 1 overlaps with image 2
    [2, 3],
    ...
  ]
}
```

### Key Functions

**`problem_format.py`:**
- `compute_overlapping_pairs(poses, overlap_distance, max_pairs_per_image)` - Find overlaps from positions

**`generate_problem.py`:**
- New parameters: `compute_overlaps`, `overlap_distance`
- Automatically computes and stores overlapping pairs

**`add_overlapping_pairs.py`:**
- Command-line utility to add overlaps to existing files
- Batch processing support

### Key Files
- `OVERLAPPING_PAIRS_FEATURE.md` - Feature documentation
- `example_overlapping_pairs.py` - Usage examples and performance analysis
- `add_overlapping_pairs.py` - Utility script

## Complete File Format

```json
{
  "format_version": "1.0",
  
  "coordinate_system": {
    "type": "UTM",
    "utm_zone": 10,
    "utm_hemisphere": "N",
    "epsg_code": 32610,
    "scene_center": [551630.75, 4180999.0, 300.0],
    "notes": "Coordinates relative to scene center for numerical stability"
  },
  
  "metadata": {
    "problem_name": "aerial_survey",
    "creation_time": "2025-10-06T10:00:00",
    "last_modified": "2025-10-06T12:30:00",
    "num_cameras": 10,
    "num_ground_correspondences": 20,
    "num_image_correspondences": 180,
    "description": "Agricultural survey with RTK GPS",
    "generation_parameters": { ... }
  },
  
  "poses": [
    [-500.0, 0.0, 0.0, 1.76, 1.76, 0.73],
    ...
  ],
  
  "ground_truth_poses": [ ... ] or null,
  
  "image_paths": [
    "images/img_001.jpg",
    ...
  ] or null,
  
  "overlapping_pairs": [
    [0, 1], [1, 2], [2, 3], ...
  ] or null,
  
  "ground_correspondences": [
    {
      "world_point": [254.77, 339.01, 5.60],
      "image_index": 0,
      "pixel": [4982.82, 341.75]
    },
    ...
  ],
  
  "image_correspondences": [
    {
      "image_index1": 0,
      "pixel1": [4037.0, 5303.0],
      "image_index2": 1,
      "pixel2": [3778.0, 1724.0]
    },
    ...
  ],
  
  "optimization_history": [
    {
      "timestamp": "2025-10-06T12:30:00",
      "optimizer_parameters": { ... },
      "losses": { ... },
      "metrics": { ... },
      "convergence_info": { ... }
    }
  ]
}
```

## New Project Structure

```
AreaDetermination/
├── solver/                              # PyTorch optimization solver
│   ├── __init__.py
│   ├── camera_pose_optimiser.py         # Main optimizer
│   ├── camera_pose_optimiser_backup.py
│   └── README.md                        # Solver documentation
│
├── problem_format.py                    # Unified format handling
├── solve_problem.py                     # Main solver script (updated)
├── generate_problem.py                  # Problem generation (updated)
│
├── DATA_FORMAT.md                       # Format specification
├── UNIFIED_FORMAT_MIGRATION.md          # Migration guide
├── COORDINATE_SYSTEM_GUIDE.md           # Coordinate system usage
├── COORDINATE_SYSTEM_CHANGES.md         # Coordinate system summary
├── OVERLAPPING_PAIRS_FEATURE.md         # Overlapping pairs documentation
├── COMPLETE_FORMAT_UPDATE_SUMMARY.md    # This file
│
├── convert_to_unified_format.py         # Batch conversion utility
├── add_overlapping_pairs.py             # Add overlaps to existing files
├── example_iterative_optimization.py    # Multi-pass optimization example
└── example_overlapping_pairs.py         # Overlapping pairs examples
```

## Complete Usage Workflow

### 1. Generate a Problem

```python
from generate_problem import generate_and_save_problem

generate_and_save_problem(
    problem_name="aerial_survey_001",
    num_ground=20,
    num_image_per_pair=50,
    position_noise_std=5.0,
    
    # Coordinate system
    utm_zone=10,
    utm_hemisphere='N',
    use_scene_center=True,
    
    # Overlapping pairs
    compute_overlaps=True,
    overlap_distance=150.0
)
```

**Result:** Creates `problems/aerial_survey_001.json` with:
- UTM Zone 10N metadata
- Scene center computed from positions
- All coordinates as offsets from scene center
- Overlapping pairs computed from proximity
- Ready for optimization

### 2. Run Optimization (First Pass)

```python
from solve_problem import solve_problem

solve_problem(
    problem_file="problems/aerial_survey_001.json",
    optimiser_type='adam',
    lr=0.01,
    img_corr_weight=1e6,
    max_iters=10000,
    save_results=True
)
```

**Result:** Updates `aerial_survey_001.json` with:
- Optimized poses (overwrites `poses` field)
- Optimization history entry appended
- All metadata preserved (UTM zone, scene center, overlapping pairs)

### 3. Refine (Second Pass)

```python
solve_problem(
    problem_file="problems/aerial_survey_001.json",  # Same file!
    optimiser_type='lbfgs',
    lr=0.1,
    img_corr_weight=2e6,
    max_iters=1000,
    save_results=True
)
```

**Result:** Further updates `aerial_survey_001.json`:
- Poses refined from previous optimization
- Second history entry appended
- Can continue iterating as needed

### 4. Feature Matching (If Needed)

```python
from problem_format import load_problem

data = load_problem("problems/aerial_survey_001.json")
overlapping_pairs = data['overlapping_pairs']

# Only match specified pairs (huge speedup!)
for idx1, idx2 in overlapping_pairs:
    img1 = load_image(data['image_paths'][idx1])
    img2 = load_image(data['image_paths'][idx2])
    matches = run_loftr(img1, img2)
    # Add to image_correspondences...
```

### 5. Convert Coordinates (If Needed)

```python
from problem_format import load_problem

data = load_problem("problems/aerial_survey_001.json")
coord_sys = data['coordinate_system']
scene_center = np.array(coord_sys['scene_center'])

# Get absolute coordinates
relative_pose = data['poses'][0][:3].numpy()
absolute_pose = relative_pose + scene_center

# Convert to lat/lon
if coord_sys['type'] == 'UTM':
    from pyproj import Proj, transform
    utm_proj = Proj(proj='utm', zone=coord_sys['utm_zone'], 
                    south=(coord_sys['utm_hemisphere']=='S'))
    latlon_proj = Proj(proj='latlong', datum='WGS84')
    lon, lat = transform(utm_proj, latlon_proj, 
                        absolute_pose[0], absolute_pose[1])
    print(f"Camera position: {lat:.6f}°N, {lon:.6f}°W")
```

## API Reference

### `problem_format.py`

| Function | Purpose |
|----------|---------|
| `load_problem(file)` | Load with auto-conversion |
| `save_problem(file, poses, ...)` | Save in unified format |
| `validate_problem_data(data)` | Validate structure |
| `compute_scene_center(poses)` | Calculate centroid |
| `compute_overlapping_pairs(poses, distance)` | Find overlaps |
| `convert_to_relative_coordinates(...)` | Absolute → relative |
| `convert_to_absolute_coordinates(...)` | Relative → absolute |
| `extract_optimization_summary(file)` | Analyze history |

### Command-Line Tools

| Script | Purpose |
|--------|---------|
| `convert_to_unified_format.py` | Convert legacy files |
| `add_overlapping_pairs.py` | Add overlaps to existing files |
| `generate_problem.py` | Generate new problems |
| `solve_problem.py` | Run optimization |

## Migration Checklist

- [x] Create unified format specification
- [x] Implement load/save functions with validation
- [x] Add coordinate system support
- [x] Add scene center handling
- [x] Add overlapping pairs support
- [x] Update problem generator
- [x] Update solver to preserve all fields
- [x] Create conversion utilities
- [x] Write comprehensive documentation
- [x] Create example scripts
- [x] Ensure backward compatibility
- [x] Validate with linting

## Benefits Summary

### 1. Unified Format
✅ Single file for input/output  
✅ Iterative refinement support  
✅ Complete history tracking  
✅ Simplified workflows  

### 2. Coordinate System
✅ Explicit georeference (UTM zones)  
✅ Lat/lon conversion support  
✅ Float32 precision: 6cm → 0.06mm  
✅ GIS interoperability (EPSG codes)  

### 3. Overlapping Pairs
✅ 10-40x feature matching speedup  
✅ Scalable to 100+ image surveys  
✅ Reproducible matching strategy  
✅ Computed from poses or flight plans  

## Documentation

### Core Documentation
1. **`DATA_FORMAT.md`** (628 lines) - Complete format specification with examples
2. **`UNIFIED_FORMAT_MIGRATION.md`** - Migration from legacy format
3. **`COORDINATE_SYSTEM_GUIDE.md`** - Coordinate system usage guide
4. **`COORDINATE_SYSTEM_CHANGES.md`** - Coordinate system summary
5. **`OVERLAPPING_PAIRS_FEATURE.md`** - Overlapping pairs documentation
6. **`solver/README.md`** - Solver documentation

### Example Scripts
7. **`example_iterative_optimization.py`** - Multi-pass optimization
8. **`example_overlapping_pairs.py`** - Performance analysis
9. **`convert_to_unified_format.py`** - Format conversion
10. **`add_overlapping_pairs.py`** - Add overlaps utility

Total: **10 documentation/example files** created or updated

## Testing

### Validate Changes

```bash
# 1. Generate a problem with all features
python generate_problem.py

# 2. Verify format
python -c "from problem_format import load_problem; \
           data = load_problem('problems/test_problem.json'); \
           print('✓ Format valid')"

# 3. Run optimization
python solve_problem.py

# 4. Check history
python -c "from problem_format import extract_optimization_summary; \
           summary = extract_optimization_summary('problems/test_problem.json'); \
           print(f'Runs: {summary[\"num_optimizations\"]}')"
```

### Convert Existing Files

```bash
# Convert to unified format
python convert_to_unified_format.py "problems/*.json"

# Add overlapping pairs
python add_overlapping_pairs.py "problems/*.json" --distance 150
```

## Backward Compatibility

**Fully backward compatible:**
- ✅ Old files load automatically (converted on-the-fly)
- ✅ All new fields are optional
- ✅ System gracefully handles missing fields
- ✅ No breaking changes to existing code

**Legacy support:**
- `nominal_poses` → `poses`
- `true_poses` → `ground_truth_poses`
- Files without coordinate_system work fine
- Files without overlapping_pairs work fine

## Quick Reference

### Generate Problem (Full Features)

```python
from generate_problem import generate_and_save_problem

generate_and_save_problem(
    problem_name="survey",
    num_ground=20,
    num_image_per_pair=50,
    position_noise_std=5.0,
    utm_zone=10,              # ← UTM info
    utm_hemisphere='N',       # ← UTM info
    use_scene_center=True,    # ← Numerical stability
    compute_overlaps=True,    # ← Matching optimization
    overlap_distance=150.0    # ← Overlap threshold
)
```

### Optimize (Iterative)

```python
from solve_problem import solve_problem

# Pass 1: Coarse
solve_problem("problems/survey.json", lr=0.02, max_iters=5000)

# Pass 2: Refine (same file!)
solve_problem("problems/survey.json", lr=0.005, max_iters=5000)
```

### Use Overlapping Pairs

```python
from problem_format import load_problem

data = load_problem("problem.json")

if data['overlapping_pairs']:
    # Only match these pairs
    for idx1, idx2 in data['overlapping_pairs']:
        matches = run_matcher(img[idx1], img[idx2])
```

### Convert Coordinates

```python
from problem_format import load_problem
import numpy as np

data = load_problem("problem.json")
coord_sys = data['coordinate_system']

# To absolute
if coord_sys and coord_sys.get('scene_center'):
    scene_center = np.array(coord_sys['scene_center'])
    absolute = data['poses'][0][:3].numpy() + scene_center
else:
    absolute = data['poses'][0][:3].numpy()

# To lat/lon
if coord_sys['type'] == 'UTM':
    from pyproj import Proj, transform
    utm = Proj(proj='utm', zone=coord_sys['utm_zone'],
               south=(coord_sys['utm_hemisphere']=='S'))
    ll = Proj(proj='latlong', datum='WGS84')
    lon, lat = transform(utm, ll, absolute[0], absolute[1])
```

## All New/Updated Files

### Core Implementation (4 files)
1. `problem_format.py` - Format handling (NEW)
2. `solve_problem.py` - Solver integration (UPDATED)
3. `generate_problem.py` - Problem generation (UPDATED)
4. `solver/__init__.py` - Module exports (NEW)

### Documentation (6 files)
5. `DATA_FORMAT.md` - Format spec (NEW)
6. `UNIFIED_FORMAT_MIGRATION.md` - Migration guide (NEW)
7. `COORDINATE_SYSTEM_GUIDE.md` - Coordinate guide (NEW)
8. `COORDINATE_SYSTEM_CHANGES.md` - Coordinate summary (NEW)
9. `OVERLAPPING_PAIRS_FEATURE.md` - Overlaps feature (NEW)
10. `solver/README.md` - Solver docs (NEW)

### Utilities & Examples (4 files)
11. `convert_to_unified_format.py` - Format converter (NEW)
12. `add_overlapping_pairs.py` - Add overlaps (NEW)
13. `example_iterative_optimization.py` - Iteration example (NEW)
14. `example_overlapping_pairs.py` - Overlaps example (NEW)

### Summary (1 file)
15. `COMPLETE_FORMAT_UPDATE_SUMMARY.md` - This file (NEW)

**Total: 15 files created/updated**

## Summary

The data format has been transformed from a simple I/O structure into a production-ready system with:

- **Unified I/O**: Single file, iterative refinement
- **Georeference**: UTM zones, EPSG codes, lat/lon conversion
- **Numerical Stability**: Scene centers solve float32 precision issues
- **Performance**: Overlapping pairs enable 10-40x matching speedup
- **Scalability**: Handles surveys with 100+ images
- **Reproducibility**: All metadata preserved and tracked
- **Backward Compatible**: Legacy files still work

The system is now ready for production photogrammetry and structure-from-motion workflows!

