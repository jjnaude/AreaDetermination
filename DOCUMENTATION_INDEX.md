# Documentation Index

Complete guide to all documentation for the camera pose optimization system.

## 📖 Getting Started

**Start here if you're new to the system:**

1. **`QUICK_REFERENCE.md`** ⭐ - Quick reference card with common commands
2. **`UTILITIES_README.md`** - Overview of all utility scripts
3. **`DATA_FORMAT.md`** - Format specification (comprehensive)

## 📚 Core Documentation

### Format Specification

- **`DATA_FORMAT.md`** (734 lines) - Complete data format specification
  - All field descriptions with examples
  - Validation rules
  - Usage patterns
  - Python code examples

### Migration & Updates

- **`UNIFIED_FORMAT_MIGRATION.md`** - Migration from legacy format
  - What changed and why
  - Migration steps
  - API changes
  - Example workflows

- **`COMPLETE_FORMAT_UPDATE_SUMMARY.md`** - Summary of all enhancements
  - Three major changes (unified format, coordinates, overlaps)
  - File structure
  - Testing procedures
  - Benefits summary

### Feature-Specific Guides

- **`COORDINATE_SYSTEM_GUIDE.md`** - Coordinate system usage
  - UTM zones and hemispheres
  - Scene centers for numerical stability
  - Lat/lon conversion
  - Float32 precision issues explained

- **`COORDINATE_SYSTEM_CHANGES.md`** - Coordinate system technical summary
  - Implementation details
  - API reference
  - Migration examples

- **`OVERLAPPING_PAIRS_FEATURE.md`** - Overlapping pairs optimization
  - Performance impact (10-40x speedup)
  - Usage examples
  - Computing overlaps
  - Best practices

- **`CSV_CONVERSION_GUIDE.md`** - Converting GPS data from CSV
  - 6DOF CSV format
  - Lat/lon to UTM conversion
  - Euler to axis-angle conversion
  - Complete workflow

### Solver Documentation

- **`solver/README.md`** - PyTorch optimization solver
  - Algorithm details
  - Loss functions
  - Weight tuning guidelines
  - GPU acceleration
  - Debugging tips

- **`OPTIMIZER_STABILITY_QUICK_START.md`** ⭐ - Optimizer stability features (NEW!)
  - Quick reference for new stability features
  - Learning rate warmup
  - Adaptive backtracking
  - Best checkpoint tracking
  - Usage examples

- **`OPTIMIZER_STABILITY_IMPROVEMENTS.md`** - Detailed stability documentation
  - Problem description and motivation
  - Technical implementation details
  - Configuration parameters
  - Troubleshooting guide
  - Migration instructions

## 🛠️ Utility Scripts

### Conversion Scripts

| Script | Purpose | Documentation |
|--------|---------|---------------|
| `convert_6dof_csv_to_problem.py` | GPS CSV → Problem JSON | `CSV_CONVERSION_GUIDE.md` |
| `convert_to_unified_format.py` | Legacy → Unified format | `UNIFIED_FORMAT_MIGRATION.md` |
| `add_overlapping_pairs.py` | Add overlaps to file | `OVERLAPPING_PAIRS_FEATURE.md` |

### Example Scripts

| Script | Purpose | Documentation |
|--------|---------|---------------|
| `example_iterative_optimization.py` | Multi-pass refinement | Inline comments |
| `example_overlapping_pairs.py` | Overlap performance demo | Inline comments |
| `test_optimizer_stability.py` | Stability features demo | `OPTIMIZER_STABILITY_QUICK_START.md` |

### Core Scripts

| Script | Purpose | Documentation |
|--------|---------|---------------|
| `generate_problem.py` | Create synthetic problems | Inline docstrings |
| `solve_problem.py` | Run optimization | `solver/README.md` |

## 📋 Quick Links by Task

### I want to...

**...understand the data format**
→ Read `DATA_FORMAT.md` (start with "File Format" section)

**...migrate from old format**
→ Follow `UNIFIED_FORMAT_MIGRATION.md`

**...import GPS data**
→ Use `convert_6dof_csv_to_problem.py` (see `CSV_CONVERSION_GUIDE.md`)

**...optimize feature matching**
→ Add overlapping pairs (see `OVERLAPPING_PAIRS_FEATURE.md`)

**...understand coordinates**
→ Read `COORDINATE_SYSTEM_GUIDE.md`

**...tune optimization**
→ Check "Weight Tuning" in `solver/README.md` or `QUICK_REFERENCE.md`

**...prevent optimizer divergence**
→ Read `OPTIMIZER_STABILITY_QUICK_START.md` (enabled by default!)

**...re-optimize an already-optimized solution**
→ Use stability features (see `OPTIMIZER_STABILITY_QUICK_START.md`)

**...run iterative optimization**
→ Run `example_iterative_optimization.py` or read `UNIFIED_FORMAT_MIGRATION.md`

**...convert lat/lon to UTM**
→ See examples in `COORDINATE_SYSTEM_GUIDE.md`

**...understand why scene centers matter**
→ Read "Float32 Precision Problem" in `COORDINATE_SYSTEM_GUIDE.md`

**...see performance comparisons**
→ Run `example_overlapping_pairs.py` or read `OVERLAPPING_PAIRS_FEATURE.md`

## 📊 Documentation Statistics

- **Total documentation files**: 14
- **Total lines of documentation**: ~5,500+
- **Code examples**: 60+
- **Usage examples**: 40+
- **Utility scripts**: 6
- **Example scripts**: 3

## 🎯 Recommended Reading Order

### For New Users:
1. `QUICK_REFERENCE.md` - Get oriented
2. `UTILITIES_README.md` - Understand tools available
3. `CSV_CONVERSION_GUIDE.md` - Import your data
4. `solver/README.md` - Run optimization

### For Advanced Users:
1. `DATA_FORMAT.md` - Full specification
2. `COORDINATE_SYSTEM_GUIDE.md` - Coordinate details
3. `OVERLAPPING_PAIRS_FEATURE.md` - Optimize matching
4. Example scripts - Learn patterns

### For Developers:
1. `COMPLETE_FORMAT_UPDATE_SUMMARY.md` - Overview of system
2. `DATA_FORMAT.md` - Format internals
3. `problem_format.py` - Source code with docstrings
4. `solver/README.md` - Optimization algorithms

## 🔍 Finding Information

### By Topic

**Coordinates & Projections:**
- Coordinate systems: `COORDINATE_SYSTEM_GUIDE.md`
- Scene centers: `COORDINATE_SYSTEM_GUIDE.md` (Float32 section)
- UTM zones: `CSV_CONVERSION_GUIDE.md`, `DATA_FORMAT.md`
- Lat/lon conversion: `COORDINATE_SYSTEM_GUIDE.md`

**Optimization:**
- Algorithm: `solver/README.md`
- Weight tuning: `solver/README.md`, `QUICK_REFERENCE.md`
- Iterative refinement: `example_iterative_optimization.py`
- Loss functions: `solver/README.md`

**Correspondences:**
- Ground correspondences: `DATA_FORMAT.md`
- Image correspondences: `DATA_FORMAT.md`
- Feature matching: `OVERLAPPING_PAIRS_FEATURE.md`

**Performance:**
- Overlapping pairs speedup: `OVERLAPPING_PAIRS_FEATURE.md`
- Numerical stability: `COORDINATE_SYSTEM_GUIDE.md`
- GPU acceleration: `solver/README.md`

### By File Type

**Markdown (.md) - Documentation:**
- Format specs: `DATA_FORMAT.md`
- Guides: `*_GUIDE.md`
- Features: `*_FEATURE.md`
- Summaries: `*_SUMMARY.md`, `*_CHANGES.md`
- Index: This file

**Python (.py) - Scripts:**
- Converters: `convert_*.py`
- Examples: `example_*.py`
- Utilities: `add_*.py`
- Core: `generate_problem.py`, `solve_problem.py`, `problem_format.py`

## 📦 Project Organization

```
AreaDetermination/
├── Documentation/
│   ├── DATA_FORMAT.md                    # Format specification
│   ├── QUICK_REFERENCE.md                # Quick reference
│   ├── UTILITIES_README.md               # This file
│   ├── DOCUMENTATION_INDEX.md            # Navigation guide
│   ├── UNIFIED_FORMAT_MIGRATION.md       # Format migration
│   ├── COORDINATE_SYSTEM_GUIDE.md        # Coordinate usage
│   ├── COORDINATE_SYSTEM_CHANGES.md      # Coordinate changes
│   ├── OVERLAPPING_PAIRS_FEATURE.md      # Overlapping pairs
│   ├── CSV_CONVERSION_GUIDE.md           # CSV import guide
│   └── COMPLETE_FORMAT_UPDATE_SUMMARY.md # Complete summary
│
├── Utilities/
│   ├── convert_6dof_csv_to_problem.py   # GPS CSV converter
│   ├── convert_to_unified_format.py     # Legacy converter
│   └── add_overlapping_pairs.py         # Add overlaps
│
├── Examples/
│   ├── example_iterative_optimization.py
│   └── example_overlapping_pairs.py
│
├── Core/
│   ├── problem_format.py                # Format handling
│   ├── generate_problem.py              # Problem generation
│   ├── solve_problem.py                 # Main solver
│   └── solver/                          # PyTorch optimizer
│       ├── camera_pose_optimiser.py
│       └── README.md
│
└── ... (other project files)
```

## 🆘 Help & Support

### For Usage Questions
1. Check `QUICK_REFERENCE.md` for common patterns
2. Review relevant guide (coordinates, overlaps, etc.)
3. Look at example scripts

### For Format Questions
1. Start with `DATA_FORMAT.md`
2. Check specific guides for details
3. Use `problem_format.validate_problem_data()` to check files

### For Performance Issues
1. Ensure `use_scene_center=True` for large coordinates
2. Use overlapping pairs to optimize matching
3. See `OVERLAPPING_PAIRS_FEATURE.md` for speedup analysis

### For Conversion Issues
1. Check the relevant conversion guide:
   - GPS data: `CSV_CONVERSION_GUIDE.md`
   - Legacy format: `UNIFIED_FORMAT_MIGRATION.md`
2. Use `--help` flag on conversion scripts
3. Validate output with `problem_format.validate_problem_data()`

## 🎓 Learning Path

### Beginner (Just want to use it)
1. `QUICK_REFERENCE.md` (15 min)
2. `CSV_CONVERSION_GUIDE.md` (20 min)
3. Run your conversion and optimization (30 min)
4. **Total: ~1 hour** to working system

### Intermediate (Want to understand it)
1. `DATA_FORMAT.md` - sections relevant to your use case (30 min)
2. `COORDINATE_SYSTEM_GUIDE.md` (30 min)
3. `OVERLAPPING_PAIRS_FEATURE.md` (20 min)
4. `solver/README.md` (30 min)
5. **Total: ~2 hours** to full understanding

### Advanced (Want to extend it)
1. All documentation above (3 hours)
2. Source code: `problem_format.py`, `solve_problem.py` (2 hours)
3. Solver internals: `solver/camera_pose_optimiser.py` (2 hours)
4. **Total: ~7 hours** to expert level

## 📝 Documentation Quality

All documentation includes:
- ✅ Clear explanations
- ✅ Code examples
- ✅ Usage patterns
- ✅ Troubleshooting sections
- ✅ Performance analysis
- ✅ Validation examples

## 🔄 Keeping Updated

When updating the system:
1. Update relevant `.md` files
2. Update examples if APIs change
3. Update `QUICK_REFERENCE.md` if common usage changes
4. Update this index if new docs are added

## Summary

The documentation suite provides comprehensive coverage for:
- **Format specification** (complete reference)
- **Usage guides** (how to accomplish tasks)
- **Feature documentation** (what's possible)
- **Examples** (working code patterns)
- **Migration** (updating from old versions)
- **Troubleshooting** (solving common issues)

Start with `QUICK_REFERENCE.md` and drill down into specific guides as needed!

