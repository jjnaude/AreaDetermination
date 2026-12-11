# Image Correspondence Diagnostic Fields

## Overview

Image correspondences now include diagnostic fields that help identify problematic matches and understand the quality of feature matching. These fields are automatically computed after optimization and saved with the problem data.

## New Fields

### 1. `is_inlier` (boolean)

**Purpose:** Indicates whether this correspondence was used in optimization or excluded as an outlier.

**Values:**
- `true`: Correspondence was used for optimization (passed robust outlier rejection)
- `false`: Correspondence was excluded as an outlier (top 10% worst coplanarity errors)

**When Present:**
- Only added after optimization with robust loss enabled
- Requires image correspondence weight > 0
- Requires more than 10 total correspondences

**Use Cases:**
- Quality control: identify which matches are problematic
- Matcher evaluation: assess feature matcher accuracy
- Debugging: understand which correspondences drive optimization
- Visualization: color-code correspondences by quality

### 2. `epipolar_error` (number, pixels)

**Purpose:** Distance from the observed pixel in image 2 to the epipolar line defined by pixel 1 and the camera poses.

**What It Measures:**
For a correspondence between pixel1 in image 1 and pixel2 in image 2:
1. Compute the fundamental matrix F from the two camera poses
2. Compute the epipolar line in image 2: `l2 = F @ pixel1`
3. Measure distance from pixel2 to this line

**Physical Interpretation:**
- **0 pixels**: Perfect correspondence with perfect poses
- **1-3 pixels**: Good correspondence (typical for accurate matches)
- **3-10 pixels**: Acceptable (may indicate minor pose or match errors)
- **>10 pixels**: Likely outlier (bad match or significant pose error)

**Use Cases:**
- Assess correspondence quality
- Identify bad matches
- Evaluate camera pose accuracy
- Compare matcher performance

### 3. `closest_epipolar_point` (array[2])

**Purpose:** The point on the epipolar line in image 2 that is closest to the observed pixel2.

**What It Shows:**
- Where pixel2 "should" be given pixel1 and the current camera poses
- The direction and magnitude of the matching error
- Visual representation of the epipolar constraint violation

**Properties:**
- Always lies on the epipolar line
- Distance to pixel2 equals `epipolar_error`
- If epipolar_error is 0, this equals pixel2

**Use Cases:**
- Visualize the direction of matching errors
- Understand systematic biases in feature matching
- Debug pose estimation issues
- Create visual overlays showing errors

## Epipolar Geometry Background

### The Epipolar Constraint

For two cameras observing the same 3D point:

```
pixel1 in image 1 → defines a ray in 3D space
pixel2 in image 2 → defines another ray in 3D space
Both rays should intersect at the 3D point
```

The **epipolar constraint** states that pixel2 must lie on a specific line (the epipolar line) in image 2. This line is determined by:
1. The position of pixel1
2. The two camera poses (positions and orientations)

### Epipolar Line Computation

```python
# 1. Compute Essential matrix: E = [t]_x * R
#    where R is rotation from camera 1 to 2
#    and t is translation from camera 1 to 2
R_1_to_2 = R_cam2_to_world.T @ R_cam1_to_world
t_1_to_2 = R_cam2_to_world.T @ (pos2 - pos1)

# Create skew-symmetric matrix for cross product
t_x = [[0, -t[2], t[1]],
       [t[2], 0, -t[0]],
       [-t[1], t[0], 0]]

E = t_x @ R_1_to_2

# 2. Compute Fundamental matrix: F = K^-T * E * K^-1
F = K_inv.T @ E @ K_inv

# 3. Compute epipolar line in image 2
epipolar_line = F @ [pixel1_u, pixel1_v, 1]

# Line equation: a*u + b*v + c = 0
a, b, c = epipolar_line
```

### Distance to Epipolar Line

```python
# Point-to-line distance formula
distance = |a * pixel2_u + b * pixel2_v + c| / sqrt(a² + b²)
```

### Closest Point on Epipolar Line

```python
# Project pixel2 perpendicularly onto the epipolar line
t = (a * pixel2_u + b * pixel2_v + c) / (a² + b²)
closest_point_u = pixel2_u - t * a
closest_point_v = pixel2_v - t * b
```

## Usage Examples

### Example 1: Quality Assessment

```python
import numpy as np
import json

with open('problem.json', 'r') as f:
    data = json.load(f)

# Analyze correspondence quality
total_corrs = len(data['image_correspondences'])
inliers = sum(1 for c in data['image_correspondences'] if c.get('is_inlier', True))
outliers = total_corrs - inliers

print(f"Image Correspondence Quality:")
print(f"  Total: {total_corrs}")
print(f"  Inliers: {inliers} ({100*inliers/total_corrs:.1f}%)")
print(f"  Outliers: {outliers} ({100*outliers/total_corrs:.1f}%)")

# Compute error statistics
inlier_errors = [c['epipolar_error'] for c in data['image_correspondences'] 
                 if c.get('is_inlier', True) and 'epipolar_error' in c]
outlier_errors = [c['epipolar_error'] for c in data['image_correspondences'] 
                  if not c.get('is_inlier', True) and 'epipolar_error' in c]

print(f"\nInlier Errors:")
print(f"  Mean: {np.mean(inlier_errors):.2f} px")
print(f"  Median: {np.median(inlier_errors):.2f} px")
print(f"  Max: {np.max(inlier_errors):.2f} px")

print(f"\nOutlier Errors:")
print(f"  Mean: {np.mean(outlier_errors):.2f} px")
print(f"  Median: {np.median(outlier_errors):.2f} px")
print(f"  Min: {np.min(outlier_errors):.2f} px")
```

### Example 2: Per-Image Pair Analysis

```python
from collections import defaultdict
import numpy as np

# Group correspondences by image pair
pair_stats = defaultdict(lambda: {'inliers': [], 'outliers': []})

for corr in data['image_correspondences']:
    pair = (corr['image_index1'], corr['image_index2'])
    error = corr.get('epipolar_error', 0)
    
    if corr.get('is_inlier', True):
        pair_stats[pair]['inliers'].append(error)
    else:
        pair_stats[pair]['outliers'].append(error)

# Analyze each pair
for pair, stats in sorted(pair_stats.items()):
    num_inliers = len(stats['inliers'])
    num_outliers = len(stats['outliers'])
    total = num_inliers + num_outliers
    outlier_rate = 100 * num_outliers / total if total > 0 else 0
    
    if stats['inliers']:
        mean_error = np.mean(stats['inliers'])
    else:
        mean_error = 0
    
    print(f"Pair {pair}: {total} corrs, {num_outliers} outliers ({outlier_rate:.1f}%), "
          f"mean inlier error: {mean_error:.2f} px")
```

### Example 3: Visualizing Error Vectors

```python
import matplotlib.pyplot as plt
import numpy as np

# Extract error vectors (pixel2 - closest_epipolar_point)
error_vectors = []
is_inliers = []

for corr in data['image_correspondences']:
    if 'closest_epipolar_point' in corr:
        pixel2 = np.array(corr['pixel2'])
        closest_epi = np.array(corr['closest_epipolar_point'])
        error_vec = pixel2 - closest_epi
        
        error_vectors.append(error_vec)
        is_inliers.append(corr.get('is_inlier', True))

error_vectors = np.array(error_vectors)
is_inliers = np.array(is_inliers)

# Separate inliers and outliers
inlier_vecs = error_vectors[is_inliers]
outlier_vecs = error_vectors[~is_inliers]

# Create quiver plot
fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 6))

# Inliers
ax1.quiver(np.zeros(len(inlier_vecs)), np.zeros(len(inlier_vecs)),
          inlier_vecs[:, 0], inlier_vecs[:, 1], 
          color='green', alpha=0.5, angles='xy', scale_units='xy', scale=1)
ax1.set_xlabel('Δu (pixels)')
ax1.set_ylabel('Δv (pixels)')
ax1.set_title(f'Inlier Error Vectors (n={len(inlier_vecs)})')
ax1.axis('equal')
ax1.grid(True)

# Outliers
if len(outlier_vecs) > 0:
    ax2.quiver(np.zeros(len(outlier_vecs)), np.zeros(len(outlier_vecs)),
              outlier_vecs[:, 0], outlier_vecs[:, 1],
              color='red', alpha=0.5, angles='xy', scale_units='xy', scale=1)
    ax2.set_xlabel('Δu (pixels)')
    ax2.set_ylabel('Δv (pixels)')
    ax2.set_title(f'Outlier Error Vectors (n={len(outlier_vecs)})')
    ax2.axis('equal')
    ax2.grid(True)

plt.tight_layout()
plt.savefig('epipolar_error_vectors.png', dpi=150)
plt.show()
```

### Example 4: Filtering Correspondences

```python
# Create filtered correspondence list (only inliers)
filtered_corrs = [corr for corr in data['image_correspondences'] 
                  if corr.get('is_inlier', True)]

print(f"Original: {len(data['image_correspondences'])} correspondences")
print(f"Filtered: {len(filtered_corrs)} correspondences")

# Save filtered version for external use
filtered_data = data.copy()
filtered_data['image_correspondences'] = filtered_corrs
filtered_data['metadata']['num_image_correspondences'] = len(filtered_corrs)

with open('problem_filtered.json', 'w') as f:
    json.dump(filtered_data, f, indent=2)
```

## Implementation Details

### Epipolar Error Computation

Located in `solve_problem.py`:

```python
def compute_epipolar_line_error(pixel1, pixel2, pose1, pose2, fx, fy, cx, cy):
    """
    Compute epipolar error using fundamental matrix.
    
    Returns:
        (epipolar_error, closest_epipolar_point)
    """
    # Extract camera poses
    # Compute fundamental matrix F
    # Compute epipolar line: l = F @ pixel1
    # Compute distance from pixel2 to line
    # Compute closest point on line to pixel2
    return error, closest_point
```

### Inlier Mask Generation

Located in `solver/camera_pose_optimiser.py`:

```python
def image_coplanarity_loss_optimized(self, ...):
    # Compute all coplanarity errors (triple products)
    # Find 90th percentile threshold
    # Create inlier mask: |triple_product| <= threshold
    # Store mask: self.img_corr_inlier_mask
    # Return loss computed only on inliers
```

### Integration

The diagnostic fields are computed after optimization in `solve_problem.py`:

```python
# After optimization
recovered_poses, final_losses, img_corr_inlier_mask = optimiser.optimise()

# Augment correspondences
augmented_img_corrs = augment_image_correspondences_with_epipolar_errors(
    img_corrs, recovered_poses, fx, fy, cx, cy, 
    inlier_mask=img_corr_inlier_mask
)

# Save with augmented correspondences
save_problem_with_both_formats(..., image_correspondences=augmented_img_corrs, ...)
```

## Benefits

### 1. Quality Control

Immediately see which correspondences are problematic:
- Outliers flagged with `is_inlier: false`
- Large `epipolar_error` values indicate issues
- Can filter or manually review bad matches

### 2. Matcher Evaluation

Assess feature matcher performance:
- Outlier rate indicates matcher accuracy
- Error distribution shows typical matching precision
- Per-image-pair analysis reveals challenging pairs

### 3. Debugging

Understand optimization behavior:
- See which correspondences contribute to loss
- Identify systematic biases in matching
- Verify that outlier rejection is working correctly

### 4. Visualization

Create informative visualizations:
- Draw error vectors on images
- Color-code matches by inlier status
- Show epipolar lines with observed and corrected points
- Overlay error magnitude as heatmap

## Typical Error Values

### Good Correspondences (Inliers)

With accurate poses and good feature matching:
- Mean epipolar error: 0.5-2 pixels
- Median epipolar error: 0.3-1 pixel
- Max epipolar error: 5-10 pixels

### Poor Correspondences (Outliers)

Incorrect matches or significant pose errors:
- Mean epipolar error: 10-100+ pixels
- Can be 100s or 1000s of pixels for completely wrong matches
- Often concentrated in challenging regions (texture-less, repetitive)

## Comparison with Ground Correspondence Metrics

| Metric | Ground Correspondences | Image Correspondences |
|--------|----------------------|---------------------|
| Error Type | Reprojection error | Epipolar error |
| Units | Pixels | Pixels |
| Perfect Value | 0 | 0 |
| Typical Good | <5 pixels | <3 pixels |
| Diagnostic Field | `projected_pixel` | `closest_epipolar_point` |
| Shows Direction | Yes (difference vector) | Yes (difference vector) |
| Requires | Known 3D point | Only two camera views |

## Workflow Example

### Step 1: Initial Optimization with All Correspondences

```bash
python solve_problem.py --img-corr-weight 1000000
```

Output:
```
[INFO] Image correspondence robust loss: using 5915/6572 inliers, excluding 657 outliers
[INFO] Epipolar errors: mean=1.23 px, median=0.87 px, max=45.67 px
[INFO] Inlier epipolar errors: mean=0.82 px, median=0.65 px
[INFO] Outlier epipolar errors: mean=15.43 px, median=12.34 px
```

### Step 2: Analyze Results

```python
# Identify which image pairs have high outlier rates
# Review outliers to understand if they're actual bad matches or pose issues
```

### Step 3: Refine (if needed)

Options:
- Adjust outlier percentage (if >10% are bad)
- Re-extract correspondences with stricter matcher thresholds
- Manually remove systematically problematic pairs
- Improve initial pose estimates

## Technical Notes

### Fundamental Matrix

The fundamental matrix F relates corresponding points in two views:
```
pixel2^T @ F @ pixel1 = 0  (for perfect correspondences)
```

For our implementation:
```python
# Essential matrix (metric)
E = [t]_x @ R_1_to_2

# Fundamental matrix (pixel coordinates)
F = K_inv.T @ E @ K_inv
```

### Point-to-Line Distance

For a line `ax + by + c = 0` and point `(x0, y0)`:
```
distance = |a*x0 + b*y0 + c| / sqrt(a² + b²)
```

### Closest Point on Line

The perpendicular from the point to the line gives the closest point:
```
t = (a*x0 + b*y0 + c) / (a² + b²)
closest_x = x0 - t*a
closest_y = y0 - t*b
```

## Limitations

1. **Symmetric Error**: Only computes distance from pixel2 to its epipolar line
   - Could also compute pixel1 to its epipolar line in image 1 (Sampson distance)
   
2. **Post-Optimization Only**: Fields computed after optimization
   - Could compute on initial poses for comparison
   
3. **All Correspondences**: Computes for all, even if many outliers
   - Could skip if correspondence count is very large

4. **No Uncertainty**: Doesn't provide confidence intervals
   - Could estimate based on pose covariance

## Future Enhancements

Potential improvements:
- Symmetric epipolar error (Sampson distance)
- Triangulated 3D point for each correspondence
- Reprojection error in both images
- Confidence scores based on geometry
- Automatic correspondence pruning

## Related Documentation

- `DATA_FORMAT.md` - Complete data format specification
- `ROBUST_IMAGE_CORRESPONDENCE_LOSS.md` - Robust loss implementation
- `ROTATION_MATRIX_BUG_FIX.md` - Bug fixes that made this work
- `solver/camera_pose_optimiser.py` - Loss function implementation
- `solve_problem.py` - Diagnostic field computation

## Version History

- **2025-01-XX**: Initial implementation
  - Added `is_inlier`, `epipolar_error`, `closest_epipolar_point` fields
  - Automatic computation during optimization
  - Integrated with robust outlier rejection
  - Usage examples and visualization code

