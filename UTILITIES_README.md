# Utility Scripts Reference

This document describes all utility scripts available for working with the camera pose optimization system.

## Conversion Utilities

### `convert_6dof_csv_to_problem.py`

Convert GPS-tagged camera data from CSV format to unified problem format.

**Purpose:** Import GPS/IMU data from aerial surveys (RTK/PPK systems)

**Usage:**
```bash
python convert_6dof_csv_to_problem.py \
    6DOF.csv \
    --output problems/survey.json \
    --name "aerial_survey" \
    --image-dir "images/survey"
```

**Input:** CSV with `filename, lon, lat, alt, heading, pitch, roll`

**Output:** Unified problem format with UTM coordinates, scene center, and sequential overlapping pairs

**See:** `CSV_CONVERSION_GUIDE.md` for details

---

### `convert_to_unified_format.py`

Convert legacy problem files to the new unified format.

**Purpose:** Migrate old problem files with separate `true_poses`/`nominal_poses` fields

**Usage:**
```bash
# Single file
python convert_to_unified_format.py problems/old_problem.json

# Batch conversion
python convert_to_unified_format.py "problems/*.json"
```

**Input:** Legacy format with `true_poses` and `nominal_poses`

**Output:** Unified format with `poses` and `ground_truth_poses`

**See:** `UNIFIED_FORMAT_MIGRATION.md`

---

### `add_overlapping_pairs.py`

Add or update overlapping_pairs field in existing problem files.

**Purpose:** Compute which image pairs overlap based on camera positions

**Usage:**
```bash
# Add to single file
python add_overlapping_pairs.py problems/survey.json --distance 150

# With max pairs per image limit
python add_overlapping_pairs.py problems/survey.json --distance 200 --max-per-image 8

# Batch processing
python add_overlapping_pairs.py "problems/*.json" --distance 150

# Force recompute
python add_overlapping_pairs.py problems/survey.json --force
```

**Parameters:**
- `--distance`, `-d`: Overlap distance threshold in meters (default: 150)
- `--max-per-image`, `-m`: Maximum pairs per image (default: unlimited)
- `--force`, `-f`: Recompute even if already present

**Output:** Updates problem file with computed overlapping_pairs

**See:** `OVERLAPPING_PAIRS_FEATURE.md`

---

## Example Scripts

### `example_iterative_optimization.py`

Demonstrates multi-pass iterative optimization.

**Purpose:** Show how to refine poses progressively with different parameters

**Features:**
- Three-pass optimization (coarse, refine, polish)
- Parameter tuning strategy
- Optimization history analysis

**Usage:**
```bash
python example_iterative_optimization.py
```

**Teaches:**
- Learning rate decay
- Weight progression
- Switching optimizers (Adam → L-BFGS)
- Analyzing optimization history

**See:** `UNIFIED_FORMAT_MIGRATION.md`

---

### `example_overlapping_pairs.py`

Demonstrates overlapping pairs computation and usage.

**Purpose:** Show performance benefits and usage patterns

**Features:**
- Performance comparison (with/without overlaps)
- Computing overlaps from positions
- Feature matching workflow example
- Scaling analysis (10-200 images)

**Usage:**
```bash
python example_overlapping_pairs.py
```

**Teaches:**
- Computing overlapping pairs
- Using overlaps in matching workflow
- Performance impact (10-40x speedup)

**See:** `OVERLAPPING_PAIRS_FEATURE.md`

---

## Solver Scripts

### `generate_problem.py`

Generate synthetic optimization problems for testing and development.

**Purpose:** Create test problems with known ground truth

**Usage:**
```python
from generate_problem import generate_and_save_problem

generate_and_save_problem(
    problem_name="test",
    num_ground=20,
    num_image_per_pair=50,
    position_noise_std=5.0,
    utm_zone=10,
    utm_hemisphere='N',
    use_scene_center=True,
    compute_overlaps=True
)
```

**Creates:**
- Synthetic camera trajectory
- Ground correspondences with known 3D positions
- Image correspondences with epipolar constraints
- Noise-corrupted nominal poses

---

### `solve_problem.py`

Main optimization solver.

**Purpose:** Optimize camera poses using correspondences

**Usage:**
```bash
# Via command line
python solve_problem.py

# Or as module
python -c "from solve_problem import solve_problem; \
           solve_problem('problems/survey.json', max_iters=10000)"
```

**Features:**
- Adam and L-BFGS optimizers
- Ground and image correspondence constraints
- Constant velocity prior
- Footprint analysis (with ground truth)
- Iterative refinement (updates same file)

**See:** `solver/README.md`

---

## Quick Command Reference

### Convert GPS Data
```bash
python convert_6dof_csv_to_problem.py flight_log.csv -o problems/survey.json
```

### Add Overlapping Pairs
```bash
python add_overlapping_pairs.py problems/survey.json --distance 150
```

### Run Optimization
```bash
python solve_problem.py  # Uses default problem_file
```

### Multi-Pass Optimization
```bash
python example_iterative_optimization.py
```

### Analyze Performance
```bash
python example_overlapping_pairs.py
```

---

## Workflow Patterns

### Pattern 1: Synthetic Testing

```bash
# Generate test problem
python generate_problem.py

# Solve
python solve_problem.py

# Analyze results
python -c "from problem_format import extract_optimization_summary; \
           print(extract_optimization_summary('problems/test_problem.json'))"
```

### Pattern 2: Real Survey (GPS-tagged)

```bash
# 1. Convert GPS data
python convert_6dof_csv_to_problem.py flight_log.csv -o problems/survey.json

# 2. Run feature matching (custom script using overlapping_pairs)
python your_matcher_script.py problems/survey.json

# 3. Optimize
python solve_problem.py

# 4. Refine
python solve_problem.py  # Again on same file
```

### Pattern 3: Legacy Migration

```bash
# 1. Convert legacy files
python convert_to_unified_format.py "problems/*.json"

# 2. Add overlapping pairs
python add_overlapping_pairs.py "problems/*.json" --distance 150

# 3. Continue with optimization
python solve_problem.py
```

---

## Script Comparison

| Script | Input | Output | Use Case |
|--------|-------|--------|----------|
| `convert_6dof_csv_to_problem.py` | GPS CSV | Problem JSON | Import real survey data |
| `convert_to_unified_format.py` | Legacy JSON | Unified JSON | Migrate old files |
| `add_overlapping_pairs.py` | Problem JSON | Updated JSON | Add overlap info |
| `generate_problem.py` | Parameters | Problem JSON | Create synthetic tests |
| `solve_problem.py` | Problem JSON | Updated JSON | Optimize poses |

---

## Common Options

### Overlap Distance

**Recommended values:**
- Nadir aerial (straight down): 100-150m
- Oblique aerial (angled): 150-250m
- Close-range terrestrial: 5-20m
- Drone surveys: 30-100m

**Rule of thumb:**
```python
overlap_distance = flight_height * 0.5  # For ~60% overlap
```

### Scene Center

**When to use:**
- ✅ Always for UTM coordinates (>1000m from origin)
- ✅ For numerical stability with float32
- ❌ Not needed for local coordinates (<100m range)

**Default:** Enabled by default (`use_scene_center=True`)

### Image Directory

When image files are organized:
```
project/
  ├── flight_log.csv
  └── images/
      ├── IMG_001.jpg
      └── IMG_002.jpg
```

Use:
```bash
python convert_6dof_csv_to_problem.py flight_log.csv -o survey.json --image-dir "images"
```

Result: `"image_paths": ["images/IMG_001.jpg", "images/IMG_002.jpg"]`

---

## Error Handling

All scripts include:
- ✅ Input validation
- ✅ Helpful error messages
- ✅ Warnings for data issues
- ✅ Graceful handling of edge cases

Common issues are documented in individual script help:
```bash
python script_name.py --help
```

---

## See Also

- **`QUICK_REFERENCE.md`** - Quick reference for all APIs
- **`DATA_FORMAT.md`** - Complete format specification
- **`CSV_CONVERSION_GUIDE.md`** - Detailed CSV conversion guide
- **`OVERLAPPING_PAIRS_FEATURE.md`** - Overlapping pairs details
- **`COORDINATE_SYSTEM_GUIDE.md`** - Coordinate system usage
- **`solver/README.md`** - Optimization algorithm details

