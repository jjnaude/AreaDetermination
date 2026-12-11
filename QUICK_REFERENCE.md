# Quick Reference Card

## Generate Problem with All Features

```python
from generate_problem import generate_and_save_problem

generate_and_save_problem(
    problem_name="my_survey",
    
    # Correspondences
    num_ground=20,                  # Ground control points
    num_image_per_pair=50,         # Image matches per pair
    
    # Noise levels
    position_noise_std=5.0,        # Initial position uncertainty (m)
    image_noise_std=1.0,           # Pixel noise (px)
    
    # Coordinate system
    utm_zone=10,                   # UTM zone (1-60)
    utm_hemisphere='N',            # 'N' or 'S'
    use_scene_center=True,         # For numerical stability
    
    # Overlapping pairs
    compute_overlaps=True,         # Auto-compute overlaps
    overlap_distance=150.0         # Distance threshold (m)
)
```

## Run Optimization

### Single Pass
```python
from solve_problem import solve_problem

solve_problem(
    problem_file="problems/my_survey.json",
    optimiser_type='adam',         # or 'lbfgs'
    lr=0.01,
    img_corr_weight=1e6,
    max_iters=10000,
    save_results=True
)
```

### Iterative Refinement
```python
# Pass 1: Coarse
solve_problem("problem.json", lr=0.02, img_corr_weight=1e5, max_iters=5000)

# Pass 2: Fine (reads optimized poses from pass 1)
solve_problem("problem.json", lr=0.005, img_corr_weight=1e6, max_iters=5000)

# Pass 3: Polish
solve_problem("problem.json", optimiser_type='lbfgs', max_iters=500)
```

## Load Problem

```python
from problem_format import load_problem

data = load_problem("problem.json")

# Access fields
poses = data['poses']                              # torch.Tensor [N, 6]
ground_truth = data['ground_truth_poses']         # or None
ground_corrs = data['ground_correspondences']     # List[Dict]
image_corrs = data['image_correspondences']       # List[Dict]
metadata = data['metadata']                       # Dict
image_paths = data['image_paths']                 # or None
overlapping_pairs = data['overlapping_pairs']     # or None
coord_sys = data['coordinate_system']             # or None
history = data['optimization_history']            # List[Dict]
```

## Coordinate Conversions

### To Absolute Coordinates
```python
coord_sys = data['coordinate_system']
scene_center = np.array(coord_sys['scene_center'])

relative_pose = data['poses'][0][:3].numpy()
absolute_pose = relative_pose + scene_center
```

### To Lat/Lon
```python
from pyproj import Proj, transform

if coord_sys['type'] == 'UTM':
    utm = Proj(proj='utm', zone=coord_sys['utm_zone'],
               south=(coord_sys['utm_hemisphere']=='S'))
    ll = Proj(proj='latlong', datum='WGS84')
    lon, lat = transform(utm, ll, absolute_pose[0], absolute_pose[1])
```

## Compute Overlapping Pairs

```python
from problem_format import compute_overlapping_pairs

overlapping_pairs = compute_overlapping_pairs(
    poses,
    overlap_distance=150.0,        # Distance threshold
    max_pairs_per_image=8          # Optional limit
)
```

## Use Overlapping Pairs for Matching

```python
data = load_problem("problem.json")
overlapping_pairs = data.get('overlapping_pairs')

if overlapping_pairs:
    for idx1, idx2 in overlapping_pairs:
        # Match only these pairs
        matches = run_matcher(images[idx1], images[idx2])
else:
    # Compute on-the-fly
    overlapping_pairs = compute_overlapping_pairs(data['poses'])
    # Then match
```

## Utilities

### Convert Legacy Format
```bash
python convert_to_unified_format.py "problems/*.json"
```

### Add Overlapping Pairs
```bash
python add_overlapping_pairs.py problem.json --distance 150
```

### Analyze Optimization History
```python
from problem_format import extract_optimization_summary

summary = extract_optimization_summary("problem.json")
print(f"Runs: {summary['num_optimizations']}")
print(f"Best loss: {summary['best_run']['losses']['total']:.6f}")
```

## File Structure

```json
{
  "format_version": "1.0",
  "coordinate_system": { "type": "UTM", "scene_center": [...], ... },
  "metadata": { "problem_name": "...", ... },
  "poses": [[x, y, z, rx, ry, rz], ...],
  "ground_truth_poses": [...] or null,
  "image_paths": [...] or null,
  "overlapping_pairs": [[0,1], [1,2], ...] or null,
  "ground_correspondences": [{...}, ...],
  "image_correspondences": [{...}, ...],
  "optimization_history": [{...}, ...]
}
```

## Weight Tuning Quick Guide

| Weight | Typical Range | Effect |
|--------|---------------|--------|
| `pose_position_weight` | 0.1 - 10 | Higher → closer to initial positions |
| `pose_orientation_weight` | 0.1 - 10 | Higher → closer to initial orientations |
| `ground_corr_weight` | 0.1 - 10 | Higher → prioritize GCP accuracy |
| `img_corr_weight` | 1e5 - 1e7 | Higher → enforce epipolar constraints |
| `constant_velocity_weight` | 1e2 - 1e4 | Higher → smoother trajectory |
| `lr` (Adam) | 0.001 - 0.05 | Higher → faster but less stable |

**Recommended starting point:**
- Coarse: `lr=0.02, img_corr_weight=1e5, cv_weight=500`
- Refine: `lr=0.005, img_corr_weight=1e6, cv_weight=1000`
- Polish: `lbfgs, img_corr_weight=1e6, cv_weight=1000`

## Common Patterns

### Pattern 1: Synthetic Test
```python
generate_and_save_problem(
    "test", num_ground=10, num_image_per_pair=20,
    position_noise_std=5.0, use_scene_center=True,
    compute_overlaps=True
)
solve_problem("problems/test.json", max_iters=10000)
```

### Pattern 2: Real Survey
```python
# 1. Create problem from real data
data = create_problem_from_gps_and_images(
    image_dir="survey_images/",
    gps_file="flight_log.csv",
    utm_zone=10, utm_hemisphere='N'
)

# 2. Compute overlaps
overlaps = compute_overlapping_pairs(data['poses'], distance=150)

# 3. Save
save_problem("survey.json", overlapping_pairs=overlaps, ...)

# 4. Run matcher on overlapping pairs only
for idx1, idx2 in overlaps:
    matches = run_loftr(images[idx1], images[idx2])
    # Add to image_correspondences

# 5. Optimize
solve_problem("survey.json", max_iters=20000)
```

### Pattern 3: Iterative Refinement
```python
for pass_num in range(3):
    solve_problem(
        "problem.json",
        lr=0.02 / (2**pass_num),         # Decay LR
        img_corr_weight=1e5 * (2**pass_num),  # Increase weight
        max_iters=5000
    )
```

## Troubleshooting

| Issue | Solution |
|-------|----------|
| "Missing required field" | Run `convert_to_unified_format.py` |
| Optimizer not improving | Add scene center: `use_scene_center=True` |
| Too slow to match images | Add overlapping pairs |
| Need lat/lon coordinates | Add UTM zone to coordinate_system |
| Want to continue optimizing | Just run `solve_problem` again on same file |

## See Also

- `DATA_FORMAT.md` - Complete specification
- `COORDINATE_SYSTEM_GUIDE.md` - Coordinate system details
- `OVERLAPPING_PAIRS_FEATURE.md` - Overlapping pairs details
- `solver/README.md` - Optimization algorithm details

