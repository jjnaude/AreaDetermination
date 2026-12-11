# Camera Pose Optimization System

**Production-ready PyTorch-based solver for camera pose estimation from GPS, ground control points, and image correspondences.**

## 🚀 Quick Start

### 1. Install Dependencies

```bash
pip install -r requirements.txt
```

### 2. Convert Your GPS Data

```bash
python convert_6dof_csv_to_problem.py \
    flight_log.csv \
    --output problems/my_survey.json \
    --image-dir "images"
```

### 3. Run Feature Matching

```python
from problem_format import load_problem

data = load_problem("problems/my_survey.json")

# Only match overlapping pairs (huge speedup!)
for idx1, idx2 in data['overlapping_pairs']:
    matches = run_your_matcher(images[idx1], images[idx2])
    # Add to image_correspondences...
```

### 4. Optimize Camera Poses

```bash
python solve_problem.py  # Uses default or edit script for your file
```

Or programmatically:

```python
from solve_problem import solve_problem

solve_problem(
    problem_file="problems/my_survey.json",
    img_corr_weight=1e6,
    max_iters=10000,
    save_results=True
)
```

**That's it!** The optimized poses are saved back to the same file.

## ✨ Key Features

### 🎯 Unified Input/Output Format
- Single JSON file for both input and output
- Iterative refinement (run solver multiple times on same file)
- Complete optimization history tracking
- Fully backward compatible

### 🌍 Coordinate System Support
- **UTM zones & hemispheres** - Proper georeference
- **Scene centers** - Solves float32 precision issues (6cm → 0.06mm)
- **EPSG codes** - GIS interoperability
- **Lat/lon conversion** - Using pyproj

### ⚡ Overlapping Pairs Optimization
- **10-40x speedup** for feature matching
- Computed from camera positions or flight plans
- Eliminates unnecessary pair-wise matching
- Essential for 100+ image surveys

### 🔧 Robust Optimization
- **PyTorch-based** - GPU acceleration when available
- **Adam & L-BFGS** optimizers
- **Multiple constraints** - GCPs, epipolar, smoothness
- **Numerical stability** - Float32 precision handling

## 📁 File Organization

```
AreaDetermination/
├── 📖 Documentation (12 files)
│   ├── DOCUMENTATION_INDEX.md          ← Start here for navigation
│   ├── QUICK_REFERENCE.md              ← Quick command reference
│   ├── DATA_FORMAT.md                  ← Complete format spec
│   └── ... (see DOCUMENTATION_INDEX.md)
│
├── 🛠️ Utilities (3 scripts)
│   ├── convert_6dof_csv_to_problem.py  ← Import GPS data
│   ├── convert_to_unified_format.py    ← Migrate legacy files
│   └── add_overlapping_pairs.py        ← Add overlap optimization
│
├── 📚 Examples (2 scripts)
│   ├── example_iterative_optimization.py
│   └── example_overlapping_pairs.py
│
├── 🧠 Solver (4 files)
│   ├── problem_format.py               ← Format handling
│   ├── generate_problem.py             ← Synthetic problems
│   ├── solve_problem.py                ← Main solver
│   └── solver/
│       ├── camera_pose_optimiser.py    ← PyTorch optimizer
│       └── README.md
│
└── ... (other project files)
```

## 📖 Documentation Guide

**New to the system?** → `QUICK_REFERENCE.md`

**Importing GPS data?** → `CSV_CONVERSION_GUIDE.md`

**Understanding coordinates?** → `COORDINATE_SYSTEM_GUIDE.md`

**Optimizing matching?** → `OVERLAPPING_PAIRS_FEATURE.md`

**Full documentation index** → `DOCUMENTATION_INDEX.md`

## 🎯 Common Workflows

### Workflow 1: GPS-Tagged Survey

```bash
# Convert GPS log
python convert_6dof_csv_to_problem.py flight_log.csv -o survey.json

# Add image correspondences (your matcher)
python run_matcher.py survey.json

# Optimize
python solve_problem.py

# Refine
python solve_problem.py  # Run again on optimized poses
```

### Workflow 2: Synthetic Testing

```python
from generate_problem import generate_and_save_problem
from solve_problem import solve_problem

# Generate
generate_and_save_problem("test", num_ground=20, position_noise_std=5.0)

# Solve
solve_problem("problems/test.json", max_iters=10000)
```

### Workflow 3: Legacy Migration

```bash
# Convert old files
python convert_to_unified_format.py "problems/*.json"

# Add optimization features
python add_overlapping_pairs.py "problems/*.json"

# Continue with normal workflow
```

## 📊 Performance

### Overlapping Pairs Impact

| Images | Without | With Overlaps | Speedup |
|--------|---------|---------------|---------|
| 20     | 190     | 50            | 3.8x    |
| 50     | 1,225   | 125           | 9.8x    |
| 100    | 4,950   | 250           | **19.8x** |
| 200    | 19,900  | 500           | **39.8x** |

*Assumes 5 overlaps per image (typical aerial survey)*

### Scene Center Impact

| Coordinate | Without Scene Center | With Scene Center |
|------------|---------------------|-------------------|
| 500,000 m  | ±6 cm precision     | ±0.06 mm precision |
| 4,000,000 m | ±50 cm precision   | ±0.06 mm precision |

*Float32 precision limits solved by scene center offsets*

## 🔧 System Requirements

**Required:**
- Python 3.7+
- PyTorch (CPU or CUDA)
- NumPy, SciPy
- pyproj (for coordinate conversion)

**Optional:**
- CUDA GPU (for faster optimization)
- Shapely (for footprint analysis)
- Matplotlib (for visualization)

**Install all:**
```bash
pip install -r requirements.txt
```

## 📝 File Format Overview

```json
{
  "format_version": "1.0",
  "coordinate_system": {
    "type": "UTM",
    "utm_zone": 10,
    "utm_hemisphere": "N",
    "scene_center": [551630.75, 4180999.0, 300.0]
  },
  "poses": [[-500.0, 0.0, 0.0, 1.76, 1.76, 0.73], ...],
  "overlapping_pairs": [[0,1], [1,2], ...],
  "ground_correspondences": [...],
  "image_correspondences": [...],
  "optimization_history": [...]
}
```

**See `DATA_FORMAT.md` for complete specification.**

## 🎓 Examples

All examples include detailed comments and demonstrate best practices:

```python
# Multi-pass iterative optimization
python example_iterative_optimization.py

# Overlapping pairs performance analysis  
python example_overlapping_pairs.py
```

## 🧪 Testing

```bash
# Generate and solve test problem
python generate_problem.py
python solve_problem.py

# Verify format
python -c "from problem_format import load_problem; \
           data = load_problem('problems/test_problem.json'); \
           print('✓ Valid format')"
```

## 📚 Documentation

**12 comprehensive guides** covering:
- ✅ Format specification
- ✅ Coordinate systems
- ✅ Feature optimization
- ✅ Migration guides
- ✅ Usage examples
- ✅ Troubleshooting

**Total: 4,000+ lines of documentation**

See `DOCUMENTATION_INDEX.md` for complete navigation.

## 🤝 Contributing

When adding features:
1. Update `DATA_FORMAT.md` if format changes
2. Update relevant guides
3. Add examples to demonstrate usage
4. Update `QUICK_REFERENCE.md` if common patterns change

## 📄 License

[Your License Here]

## 🙏 Acknowledgments

Built using:
- PyTorch for optimization
- pyproj for coordinate transformations
- scipy for rotation mathematics
- Shapely for geometric analysis

## 📞 Support

- **Documentation**: Start with `DOCUMENTATION_INDEX.md`
- **Quick Help**: See `QUICK_REFERENCE.md`
- **Issues**: Check troubleshooting sections in guides

---

**Ready to optimize your camera poses!** 🎉

Start with the Quick Reference: `QUICK_REFERENCE.md`

