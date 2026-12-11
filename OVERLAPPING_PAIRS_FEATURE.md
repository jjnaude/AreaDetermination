# Overlapping Pairs Feature

## Overview

Added `overlapping_pairs` field to the unified data format to optimize feature matching workflows. This field specifies which image pairs are known to overlap, eliminating the need to run expensive matching operations on all possible pairs.

## The Problem

Feature matching is computationally expensive (especially with deep learning matchers like LoFTR, SuperGlue, etc.). Without guidance, you must test all possible image pairs:

- **10 images**: 45 pairs
- **20 images**: 190 pairs  
- **50 images**: 1,225 pairs
- **100 images**: 4,950 pairs
- **200 images**: 19,900 pairs

This is **O(N²)** complexity, which quickly becomes prohibitive for large surveys.

## The Solution

The `overlapping_pairs` field explicitly lists which image pairs overlap, typically based on:
- GPS positions / camera poses
- Flight planning data
- Previous analysis

This reduces matching to **O(N·k)** where k is the average overlaps per image (typically 3-8 for aerial surveys).

**Speedup Example:**
- 100 images with 5 neighbors each: 4,950 → 250 pairs (**20x faster!**)

## Data Format

### Field Specification

```json
{
  "overlapping_pairs": [
    [0, 1],   // Image 0 overlaps with image 1
    [1, 2],   // Image 1 overlaps with image 2
    [2, 3],   // etc.
    ...
  ]
}
```

**Format:**
- Array of 2-element arrays `[index1, index2]`
- Indices are 0-based, referring to `poses` array positions
- Typically `index1 < index2` (but not required)
- Optional field (can be omitted or `null`)

## Usage

### 1. Computing Overlapping Pairs

#### From Camera Positions

```python
from problem_format import compute_overlapping_pairs, load_problem

# Load problem
data = load_problem("problem.json")

# Compute based on proximity
overlapping_pairs = compute_overlapping_pairs(
    data['poses'],
    overlap_distance=150.0,  # meters
    max_pairs_per_image=8    # optional limit
)

print(f"Found {len(overlapping_pairs)} overlapping pairs")
```

#### During Problem Generation

```python
from generate_problem import generate_and_save_problem

generate_and_save_problem(
    problem_name="my_survey",
    num_ground=20,
    num_image_per_pair=50,
    compute_overlaps=True,      # Auto-compute overlaps
    overlap_distance=150.0      # Distance threshold
)
```

### 2. Using Overlapping Pairs in Matching

```python
from problem_format import load_problem

# Load problem
data = load_problem("problem.json")
overlapping_pairs = data.get('overlapping_pairs')

if overlapping_pairs:
    # Only match specified pairs
    for idx1, idx2 in overlapping_pairs:
        img1 = load_image(data['image_paths'][idx1])
        img2 = load_image(data['image_paths'][idx2])
        
        # Run expensive matcher only on overlapping pairs
        matches = run_loftr_matcher(img1, img2)
        
        # Process matches...
else:
    # Fallback: compute overlaps or match all pairs
    overlapping_pairs = compute_overlapping_pairs(
        data['poses'],
        overlap_distance=150.0
    )
    # Then match as above
```

## Implementation Details

### Files Modified

**`DATA_FORMAT.md`**:
- Added comprehensive documentation for `overlapping_pairs` field
- Examples for sequential, grid, and dense coverage patterns
- Python code examples

**`problem_format.py`**:
- New function: `compute_overlapping_pairs()` with distance-based and max-pairs-per-image filtering
- Updated `validate_problem_data()` to validate overlapping pairs
- Updated `load_problem()` and `save_problem()` to handle the field
- Returns overlapping_pairs in loaded data dictionary

**`generate_problem.py`**:
- New parameters: `compute_overlaps` and `overlap_distance`
- Automatically computes overlapping pairs from true poses if requested
- Stores in generated problem files

**`solve_problem.py`**:
- Loads and preserves `overlapping_pairs` through optimization
- Passes through when saving optimized results

**`example_overlapping_pairs.py`**:
- Complete example showing performance benefits
- Demonstrates computation and usage workflows
- Performance comparison for different dataset sizes

### Validation

The format validation ensures:
- Each pair is a 2-element array
- Indices are integers
- Indices are within bounds `[0, num_cameras)`
- Handles duplicate pairs gracefully

### Algorithm

`compute_overlapping_pairs()` algorithm:

1. Compute pairwise distances between all camera positions
2. Filter pairs where distance < overlap_distance
3. Sort by distance (closest first)
4. Optionally limit pairs per image (for performance)
5. Return list of [index1, index2] pairs

**Complexity:** O(N²) computation, but only done once and stored.

## Examples

### Sequential Survey (Straight Line)

```json
"overlapping_pairs": [
  [0, 1], [1, 2], [2, 3], [3, 4], [4, 5]
]
```
6 images → 5 pairs (vs 15 all-pairs)

### Grid Pattern

```json
"overlapping_pairs": [
  // Horizontal overlaps
  [0, 1], [1, 2],
  [3, 4], [4, 5],
  [6, 7], [7, 8],
  
  // Vertical overlaps
  [0, 3], [1, 4], [2, 5],
  [3, 6], [4, 7], [5, 8]
]
```
9 images (3×3 grid) → 12 pairs (vs 36 all-pairs)

### Dense Overlapping Coverage

```json
"overlapping_pairs": [
  [0, 1], [0, 2],           // Image 0 overlaps with 1, 2
  [1, 2], [1, 3],           // Image 1 overlaps with 2, 3
  [2, 3], [2, 4]            // Image 2 overlaps with 3, 4
]
```

## Performance Impact

### Computational Savings

| N Images | All Pairs | Overlaps (k=5) | Speedup |
|----------|-----------|----------------|---------|
| 10       | 45        | 25             | 1.8x    |
| 20       | 190       | 50             | 3.8x    |
| 50       | 1,225     | 125            | 9.8x    |
| 100      | 4,950     | 250            | 19.8x   |
| 200      | 19,900    | 500            | 39.8x   |

Assumes k=5 overlaps per image (typical for aerial surveys).

### Real-World Impact

For a deep learning matcher (e.g., LoFTR) taking ~2 seconds per pair:

**100 images:**
- Without overlapping_pairs: 4,950 pairs × 2s = **2.75 hours**
- With overlapping_pairs: 250 pairs × 2s = **8.3 minutes**
- **Time saved: 2.6 hours (95% reduction!)**

## Best Practices

### 1. Be Conservative

Include slightly more pairs than strictly necessary:
```python
overlapping_pairs = compute_overlapping_pairs(
    poses,
    overlap_distance=180.0  # Slightly larger than minimum
)
```

Missing an overlapping pair → no correspondences → poor optimization.

### 2. Use Flight Planning Data

If available, derive overlaps from:
- Flight plan waypoints
- Designed overlap percentages
- Mission planning software

This is more reliable than GPS positions for planned surveys.

### 3. Validate After Matching

After running feature matching:
```python
# Check for pairs with no matches
for idx1, idx2 in overlapping_pairs:
    matches = get_matches(idx1, idx2)
    if len(matches) == 0:
        print(f"Warning: No matches found for pair [{idx1}, {idx2}]")
```

### 4. Consider Terrain

In mountainous terrain, cameras may be close in 2D but not overlap due to viewing angles. Consider:
- Viewing direction in overlap computation
- Terrain occlusion
- Altitude differences

### 5. Store in Problem File

Always save overlapping_pairs in the problem file:
- Enables reproducibility
- Documents matching strategy
- Saves recomputation time

## Backward Compatibility

Fully backward compatible:
- Field is optional
- Files without `overlapping_pairs` load normally
- System degrades gracefully (compute on-the-fly or match all pairs)

## Future Enhancements

Possible extensions:
1. **Confidence scores**: Weight pairs by expected overlap quality
2. **Directional overlaps**: Account for viewing angles
3. **Semantic grouping**: Group by terrain type or scene content
4. **Adaptive distance**: Vary threshold by altitude or resolution

## Summary

The `overlapping_pairs` field provides:
- **Massive speedup** for feature matching (10-40x typical)
- **Explicit documentation** of image relationships
- **Reproducible workflows** with stored overlap information
- **Scalability** to large surveys (100+ images)

Essential for production photogrammetry and SfM pipelines!

