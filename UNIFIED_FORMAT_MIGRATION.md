# Unified Format Migration Guide

This document summarizes the changes made to unify the input/output format for the camera pose optimization solver.

## What Changed?

### Before (Legacy Format)

**Input** (`test_problem.json`):
```json
{
  "metadata": { "problem_name": "...", "generation_time": "..." },
  "true_poses": [[x, y, z, rx, ry, rz], ...],
  "nominal_poses": [[x, y, z, rx, ry, rz], ...],
  "ground_correspondences": [...],
  "image_correspondences": [...]
}
```

**Output** (`test_problem_results.json` - separate file):
```json
{
  "problem_name": "...",
  "optimization_parameters": {...},
  "losses": {...},
  "footprint_analysis": {...},
  "position_errors": {...}
}
```

### After (Unified Format)

**Single File** (`test_problem.json` - both input and output):
```json
{
  "format_version": "1.0",
  "metadata": { "problem_name": "...", "creation_time": "...", "last_modified": "..." },
  "poses": [[x, y, z, rx, ry, rz], ...],
  "ground_truth_poses": [[x, y, z, rx, ry, rz], ...] or null,
  "image_paths": ["img1.jpg", "img2.jpg", ...] or null,
  "ground_correspondences": [...],
  "image_correspondences": [...],
  "optimization_history": [
    {
      "timestamp": "...",
      "optimizer_parameters": {...},
      "losses": {...},
      "metrics": {...}
    },
    ...
  ]
}
```

## Key Improvements

1. **Single File Format**: Input and output are the same format, eliminating confusion
2. **Iterative Optimization**: Run solver multiple times on the same file, each run appends to history
3. **Optional Fields**: Ground truth and image paths are optional, supporting real-world workflows
4. **History Tracking**: Complete optimization history preserved in the problem file
5. **Backward Compatible**: Automatically converts legacy files when loading

## Migration Steps

### 1. Convert Existing Problems

```bash
# Convert a single file
python convert_to_unified_format.py problems/test_problem.json

# Convert all files in a directory
python convert_to_unified_format.py "problems/*.json"
```

### 2. Update Your Code

#### Old Way:
```python
from solve_problem import load_problem

data = load_problem("problem.json")
true_poses = data['true_poses']
nominal_poses = data['nominal_poses']
```

#### New Way:
```python
from problem_format import load_problem

data = load_problem("problem.json")
poses = data['poses']  # Current/initial poses
ground_truth_poses = data['ground_truth_poses']  # May be None

if ground_truth_poses is not None:
    # Can compute error metrics
    pass
else:
    # Real-world workflow without ground truth
    pass
```

### 3. Run Iterative Optimization

```python
from solve_problem import solve_problem

# First pass: coarse optimization
solve_problem(
    problem_file="problem.json",
    lr=0.02,
    img_corr_weight=1e5,
    max_iters=5000,
    save_results=True
)

# Second pass: refinement (reads optimized poses from first pass)
solve_problem(
    problem_file="problem.json",  # Same file!
    lr=0.005,
    img_corr_weight=1e6,
    max_iters=5000,
    save_results=True
)

# History now contains both optimization runs
```

## New Files

1. **`problem_format.py`**: Core format handling
   - `load_problem()`: Load problems (auto-converts legacy)
   - `save_problem()`: Save in unified format
   - `validate_problem_data()`: Validate structure
   - `convert_legacy_format()`: Convert old files
   - `extract_optimization_summary()`: Analyze history

2. **`DATA_FORMAT.md`**: Complete format specification
   - Field descriptions
   - Usage examples
   - Validation rules
   - Backward compatibility notes

3. **`convert_to_unified_format.py`**: Conversion utility
   - Command-line tool for batch conversion
   - Preserves all data from legacy format

4. **`example_iterative_optimization.py`**: Example workflow
   - Demonstrates multi-pass optimization
   - Shows history analysis
   - Best practices for weight tuning

5. **`solver/README.md`**: Solver documentation
   - Usage examples
   - Weight tuning guidelines
   - Optimization strategies
   - Technical details

## Benefits

### For Development
- **Simpler Workflow**: One file to manage instead of two
- **Version Control Friendly**: Git can track optimization progress
- **Reproducible**: Complete parameter history preserved

### For Real-World Use
- **Flexible**: Ground truth is optional
- **Practical**: Can attach image paths for validation
- **Iterative**: Refine poses incrementally

### For Research
- **Traceable**: Full optimization history
- **Comparable**: Standardized format across experiments
- **Shareable**: One file contains everything

## API Changes

### Updated Functions

#### `solve_problem.py`
- Now uses `load_problem()` from `problem_format`
- Saves results back to same file (not separate `_results.json`)
- Handles optional ground truth gracefully
- All metrics computed only when ground truth available

#### `generate_problem.py`
- Uses `save_problem()` from `problem_format`
- Creates unified format directly

### New Functions

#### `problem_format.py`
- `load_problem(file, verbose)`: Load with auto-conversion
- `save_problem(file, poses, ...)`: Save unified format
- `validate_problem_data(data)`: Validate structure
- `convert_legacy_format(data)`: Convert old format
- `extract_optimization_summary(file)`: Analyze history

## Example: Complete Workflow

```python
# 1. Generate a problem
from generate_problem import generate_and_save_problem

generate_and_save_problem(
    problem_name="my_survey",
    num_ground=20,
    num_image_per_pair=50,
    position_noise_std=5.0
)

# 2. First optimization
from solve_problem import solve_problem

solve_problem(
    problem_file="problems/my_survey.json",
    optimiser_type='adam',
    lr=0.01,
    img_corr_weight=1e6,
    max_iters=10000,
    save_results=True
)

# 3. Refine with different settings
solve_problem(
    problem_file="problems/my_survey.json",  # Same file!
    optimiser_type='lbfgs',
    lr=0.1,
    img_corr_weight=2e6,
    max_iters=1000,
    save_results=True
)

# 4. Analyze results
from problem_format import extract_optimization_summary

summary = extract_optimization_summary("problems/my_survey.json")
print(f"Total runs: {summary['num_optimizations']}")
print(f"Best loss: {summary['best_run']['losses']['total']:.6f}")
print(f"Latest median error: {summary['latest_run']['metrics']['position_errors']['median']:.3f} m")
```

## Testing

To verify the migration:

1. **Convert existing problems**:
   ```bash
   python convert_to_unified_format.py "problems/test_problem.json"
   ```

2. **Run solver on converted file**:
   ```bash
   python solve_problem.py
   ```

3. **Check optimization history**:
   ```python
   from problem_format import load_problem
   data = load_problem("problems/test_problem.json")
   print(f"Optimization runs: {len(data['optimization_history'])}")
   ```

4. **Try iterative optimization**:
   ```bash
   python example_iterative_optimization.py
   ```

## Troubleshooting

### "Missing required field" Error
**Cause**: Old file format
**Solution**: Run `convert_to_unified_format.py` on the file

### "Ground truth not available" Messages
**Expected**: These are informational, not errors
**Meaning**: Solver works fine without ground truth, just skips error analysis

### Visualization Shows Only Nominal/Recovered
**Expected**: When no ground truth is available
**Meaning**: Working as designed for real-world workflows

## Support

- **Format Spec**: See `DATA_FORMAT.md`
- **Solver Docs**: See `solver/README.md`
- **Examples**: See `example_iterative_optimization.py`
- **Validation**: Use `problem_format.validate_problem_data()`

## Summary

The unified format makes the solver more flexible, practical, and easier to use while maintaining full backward compatibility. All existing problems can be automatically converted, and the new format enables powerful workflows like iterative refinement that weren't possible before.

