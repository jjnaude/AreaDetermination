# 6DOF CSV Conversion Guide

This guide explains how to convert 6DOF CSV files (containing GPS positions and orientations) into the unified problem format.

## CSV File Format

The expected CSV format is:

```csv
filename, longitude, latitude, altitude, heading, pitch, roll
```

**Fields:**
1. **filename**: Image filename (e.g., `IMG_001.JPG`)
2. **longitude**: Longitude in decimal degrees (WGS84)
3. **latitude**: Latitude in decimal degrees (WGS84, negative for southern hemisphere)
4. **altitude**: Altitude in meters (above WGS84 ellipsoid)
5. **heading**: Heading/yaw in degrees (0° = North, clockwise positive)
6. **pitch**: Pitch in degrees (positive = nose up)
7. **roll**: Roll in degrees (positive = right wing down)

**Example (`6DOF.csv`):**
```csv
Sango_L_B__08206_D3_04092024.JPG, 32.15570835, -20.17221771, 873.43,96,-57,0
Sango_L_B__08207_D3_04092024.JPG, 32.15451792, -20.17215239, 881.77,96,-57,0
Sango_L_B__08208_D3_04092024.JPG, 32.15317911, -20.17213546, 892.92,96,-57,0
```

## Conversion Script Usage

### Basic Usage

```bash
python convert_6dof_csv_to_problem.py \
    viewer-vite/viewer/public/6DOF.csv \
    --output problems/sango_survey.json
```

### With Options

```bash
python convert_6dof_csv_to_problem.py \
    6DOF.csv \
    --output problems/survey.json \
    --name "aerial_survey_001" \
    --image-dir "images/survey"
```

### Command-Line Arguments

| Argument | Short | Required | Description |
|----------|-------|----------|-------------|
| `csv_file` | - | Yes | Path to input 6DOF CSV file |
| `--output` | `-o` | Yes | Output problem JSON file path |
| `--name` | `-n` | No | Problem name (default: CSV filename) |
| `--image-dir` | `-d` | No | Directory to prepend to image filenames |
| `--no-scene-center` | - | No | Store absolute coords instead of relative |

## What the Script Does

### 1. Parse CSV File

Reads the CSV and extracts:
- Image filenames
- GPS coordinates (lat/lon)
- Altitudes
- Orientations (heading/pitch/roll)

### 2. Convert Lat/Lon to UTM

**Automatic UTM zone detection:**
- Computes zone from longitude: `zone = int((lon + 180) / 6) + 1`
- Detects hemisphere from latitude: `'N'` if lat ≥ 0, else `'S'`
- Uses `pyproj` for accurate transformation

**Example:**
- Lat: -20.172°, Lon: 32.156° → UTM Zone 36S
- Coordinates: ~400,000m E, ~7,700,000m N

### 3. Convert Euler Angles to Axis-Angle

**Euler Angles** (heading/pitch/roll in degrees):
- Standard aerial photography convention
- Heading: rotation about Z-axis (vertical)
- Pitch: rotation about Y-axis (lateral)
- Roll: rotation about X-axis (longitudinal)

**Axis-Angle** (rotation vector in radians):
- Direction: axis of rotation
- Magnitude: angle of rotation
- Used by the optimization solver

**Conversion uses scipy.spatial.transform.Rotation:**
```python
rot = Rotation.from_euler('ZYX', [heading, pitch, roll])
axis_angle = rot.as_rotvec()  # Returns [rx, ry, rz]
```

### 4. Compute Scene Center

Calculates the centroid of all camera positions in UTM coordinates:

```python
scene_center = mean([
    [easting1, northing1, alt1],
    [easting2, northing2, alt2],
    ...
])
```

Then expresses all positions as offsets from this center for numerical stability.

### 5. Create Overlapping Pairs

For sequential aerial surveys, assumes each image overlaps only with adjacent images:

```python
overlapping_pairs = [
    [0, 1],   # Image 0 ↔ Image 1
    [1, 2],   # Image 1 ↔ Image 2
    [2, 3],   # Image 2 ↔ Image 3
    ...
]
```

### 6. Build Image Paths

Constructs image paths from filenames:
- Without `--image-dir`: `Sango_L_B__08206_D3_04092024.JPG`
- With `--image-dir images`: `images/Sango_L_B__08206_D3_04092024.JPG`

### 7. Save in Unified Format

Creates a complete problem file with:
- ✅ Poses in UTM coordinates (relative to scene center)
- ✅ Coordinate system metadata (UTM zone, hemisphere, EPSG)
- ✅ Image paths
- ✅ Overlapping pairs (sequential)
- ✅ Empty ground and image correspondences (to be filled later)

## Output File Structure

```json
{
  "format_version": "1.0",
  
  "coordinate_system": {
    "type": "UTM",
    "utm_zone": 36,
    "utm_hemisphere": "S",
    "epsg_code": 32736,
    "scene_center": [399842.15, 7768234.52, 882.23],
    "notes": "Coordinates relative to scene center for numerical stability"
  },
  
  "metadata": {
    "problem_name": "sango_survey",
    "creation_time": "2025-10-06T14:30:00.000000",
    "last_modified": "2025-10-06T14:30:00.000000",
    "num_cameras": 10,
    "num_ground_correspondences": 0,
    "num_image_correspondences": 0,
    "description": "Converted from 6DOF.csv. GPS-based initial poses...",
    "source_file": "viewer-vite/viewer/public/6DOF.csv"
  },
  
  "poses": [
    [-123.45, -15.67, -8.80, 1.6755, 0.9948, 0.0],
    [-234.56, -19.81, -0.46, 1.6755, 0.9948, 0.0],
    ...
  ],
  
  "ground_truth_poses": null,
  
  "image_paths": [
    "viewer-vite/viewer/public/images/Sango_L_B__08206_D3_04092024.JPG",
    "viewer-vite/viewer/public/images/Sango_L_B__08207_D3_04092024.JPG",
    ...
  ],
  
  "overlapping_pairs": [
    [0, 1], [1, 2], [2, 3], [3, 4], [4, 5], 
    [5, 6], [6, 7], [7, 8], [8, 9]
  ],
  
  "ground_correspondences": [],
  
  "image_correspondences": []
}
```

## Next Steps After Conversion

### Step 1: Feature Matching

Use the overlapping pairs to extract image correspondences:

```python
from problem_format import load_problem, save_problem

# Load converted problem
data = load_problem("problems/sango_survey.json")

# Run matcher on overlapping pairs only
all_correspondences = []

for idx1, idx2 in data['overlapping_pairs']:
    img1 = load_image(data['image_paths'][idx1])
    img2 = load_image(data['image_paths'][idx2])
    
    # Run your matcher (LoFTR, SuperGlue, SIFT, etc.)
    matches = run_matcher(img1, img2)
    
    # Convert to correspondence format
    for match in matches:
        all_correspondences.append({
            'image_index1': idx1,
            'pixel1': [match['u1'], match['v1']],
            'image_index2': idx2,
            'pixel2': [match['u2'], match['v2']]
        })

# Update metadata
data['metadata']['num_image_correspondences'] = len(all_correspondences)

# Save with correspondences
save_problem(
    "problems/sango_survey.json",
    poses=data['poses'],
    ground_correspondences=[],
    image_correspondences=all_correspondences,
    metadata=data['metadata'],
    image_paths=data['image_paths'],
    overlapping_pairs=data['overlapping_pairs'],
    coordinate_system=data['coordinate_system']
)
```

### Step 2: Add Ground Control Points (Optional)

If you have surveyed ground control points:

```python
# Add GCPs in absolute UTM coordinates
scene_center = np.array(data['coordinate_system']['scene_center'])

gcps = [
    {
        'world_point': ([400000.5, 7768300.2, 5.5] - scene_center).tolist(),
        'image_index': 3,
        'pixel': [2500.0, 3000.0]
    },
    # ... more GCPs
]

# Update and save
data['metadata']['num_ground_correspondences'] = len(gcps)
save_problem(..., ground_correspondences=gcps, ...)
```

### Step 3: Optimize Poses

```python
from solve_problem import solve_problem

solve_problem(
    problem_file="problems/sango_survey.json",
    optimiser_type='adam',
    lr=0.01,
    pose_position_weight=10.0,      # Trust GPS positions somewhat
    pose_orientation_weight=10.0,   # Trust GPS orientations somewhat
    ground_corr_weight=1.0,
    img_corr_weight=1e6,
    constant_velocity_weight=1e3,
    max_iters=15000,
    save_results=True
)
```

## Important Notes

### GPS Coordinate Convention

The script assumes the CSV uses:
- **Column 2**: Longitude (East positive, -180 to +180)
- **Column 3**: Latitude (North positive, -90 to +90)

If your CSV uses a different order, modify the parsing in `parse_6dof_csv()`.

### Orientation Convention

The script assumes **aerial photography convention**:
- **Heading** (yaw): Rotation about Z-axis (vertical), 0° = North, clockwise positive
- **Pitch**: Rotation about Y-axis, positive = nose up
- **Roll**: Rotation about X-axis, positive = right wing down
- **Order**: ZYX (heading applied first, then pitch, then roll)

If your data uses a different convention, modify `euler_to_axis_angle()`.

### Altitude Reference

The script assumes altitude is **above the WGS84 ellipsoid**. If your altitudes are:
- **Above mean sea level (MSL)**: Add geoid undulation correction
- **Above ground level (AGL)**: Add ground elevation

### Sequential Overlapping Pairs

The script creates **sequential overlaps only** (each image overlaps with prev/next):

```python
[[0,1], [1,2], [2,3], ...]
```

If your survey has a different pattern (grid, cross-hatch, etc.), you can:

1. **Compute from positions after conversion:**
```bash
python add_overlapping_pairs.py problems/sango_survey.json --distance 200
```

2. **Or manually edit** the JSON file to add more pairs

## Validation

After conversion, verify the output:

```python
from problem_format import load_problem

data = load_problem("problems/sango_survey.json")

print(f"Problem: {data['metadata']['problem_name']}")
print(f"Cameras: {len(data['poses'])}")
print(f"UTM Zone: {data['coordinate_system']['utm_zone']}{data['coordinate_system']['utm_hemisphere']}")
print(f"Scene center: {data['coordinate_system']['scene_center']}")
print(f"Overlapping pairs: {len(data['overlapping_pairs'])}")
print(f"Image paths: {len(data['image_paths'])}")

# Check coordinate conversion
scene_center = np.array(data['coordinate_system']['scene_center'])
first_pose_relative = data['poses'][0][:3].numpy()
first_pose_absolute = first_pose_relative + scene_center

print(f"\nFirst camera:")
print(f"  Relative: {first_pose_relative}")
print(f"  Absolute (UTM): {first_pose_absolute}")
```

## Example: Complete Workflow

```bash
# 1. Convert CSV to problem format
python convert_6dof_csv_to_problem.py \
    flight_log.csv \
    --output problems/survey.json \
    --name "field_survey_20251006" \
    --image-dir "data/images"

# 2. Run feature matching on overlapping pairs
# (Custom script using data['overlapping_pairs'])
python run_feature_matching.py problems/survey.json

# 3. Optionally add more overlapping pairs
python add_overlapping_pairs.py problems/survey.json --distance 200

# 4. Add ground control points if available
# (Manually edit JSON or write custom script)

# 5. Run optimization
python solve_problem.py

# 6. Refine iteratively
python solve_problem.py  # Runs again on optimized poses
```

## Troubleshooting

### Issue: Wrong UTM Zone

**Problem:** Cameras span multiple UTM zones  
**Symptom:** Warning message during conversion  
**Solution:** System uses zone from first camera. For best results, ensure all cameras are in same zone.

### Issue: Orientation Looks Wrong

**Problem:** Different Euler angle convention  
**Solution:** Modify `euler_to_axis_angle()` function:

```python
# Try different conventions:
rot = Rotation.from_euler('ZYX', [heading, pitch, roll])  # Current
# or
rot = Rotation.from_euler('XYZ', [roll, pitch, heading])
# or  
rot = Rotation.from_euler('ZXY', [heading, roll, pitch])
```

Test by visualizing camera orientations after conversion.

### Issue: Altitude Reference

**Problem:** Altitudes relative to sea level or ground  
**Solution:** Add offset before conversion:

```python
# In parse_6dof_csv(), after parsing altitude:
altitude = float(row[3])
altitude += geoid_undulation  # If altitude is MSL
# or
altitude += ground_elevation  # If altitude is AGL
```

### Issue: Need More Overlap Pairs

**Problem:** Sequential pairs insufficient (grid survey, etc.)  
**Solution:** After conversion, add more pairs:

```bash
python add_overlapping_pairs.py problems/survey.json --distance 200
```

This computes all pairs within 200m, not just sequential.

## Dependencies

Required Python packages:
- `pyproj` - For lat/lon to UTM conversion
- `scipy` - For Euler to axis-angle conversion
- `torch` - For tensor operations
- `numpy` - For numerical operations

Install with:
```bash
pip install pyproj scipy torch numpy
```

Or use the project requirements:
```bash
pip install -r requirements.txt
```

## Output Validation

The conversion creates a valid problem file with:

✅ **Coordinate System**
- Type: UTM
- Zone and hemisphere auto-detected
- EPSG code computed
- Scene center from position centroid

✅ **Poses**
- Positions in UTM (relative to scene center)
- Orientations in axis-angle representation
- Ready for optimization

✅ **Image Paths**
- Stored with optional directory prefix
- Ready for feature matching

✅ **Overlapping Pairs**
- Sequential pairs created
- Can be extended later

✅ **Empty Correspondences**
- Ready to be filled by feature matching
- Ready to accept ground control points

## Integration with Matcher

After conversion, use overlapping pairs to optimize matching:

```python
from problem_format import load_problem

data = load_problem("problems/survey.json")

# Your matcher (e.g., LoFTR)
from matcher.loftrMatch import run_loftr_matching

correspondences = []

# Only match overlapping pairs!
for idx1, idx2 in data['overlapping_pairs']:
    img1_path = data['image_paths'][idx1]
    img2_path = data['image_paths'][idx2]
    
    matches = run_loftr_matching(img1_path, img2_path)
    
    for match in matches:
        correspondences.append({
            'image_index1': idx1,
            'pixel1': [float(match['x1']), float(match['y1'])],
            'image_index2': idx2,
            'pixel2': [float(match['x2']), float(match['y2'])]
        })

# Save back to problem file
# ... (update and save)
```

## Summary

The `convert_6dof_csv_to_problem.py` script provides a streamlined workflow for converting GPS-tagged aerial imagery into the optimization framework:

1. **Automatic** coordinate system detection and conversion
2. **Numerical stability** via scene center
3. **Efficient matching** via overlapping pairs
4. **Production ready** output in unified format

Perfect for processing RTK/PPK GPS-tagged aerial surveys!

