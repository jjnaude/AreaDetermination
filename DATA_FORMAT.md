# Camera Pose Optimization Data Format

This document describes the unified data format used for camera pose optimization problems. This format serves as both input and output for the optimization solver, enabling iterative refinement of camera poses.

## File Format

The data is stored as JSON with the following structure:

```json
{
  "format_version": "1.0",
  "coordinate_system": { ... },
  "metadata": { ... },
  "poses": [ ... ],
  "ground_truth_poses": [ ... ],
  "image_paths": [ ... ],
  "overlapping_pairs": [ ... ],
  "ground_correspondences": [ ... ],
  "image_correspondences": [ ... ],
  "optimization_history": [ ... ]
}
```

## Field Descriptions

### `format_version` (string, required)

Version of the data format specification. Current version is `"1.0"`.

**Example:**
```json
"format_version": "1.0"
```

---

### `coordinate_system` (object, optional but recommended)

Defines the coordinate reference system and origin for all 3D coordinates in the file. This is critical for:
- Converting between coordinate systems (UTM ↔ Lat/Lon)
- Numerical stability (working with smaller coordinate values)
- Reproducibility (explicit coordinate transformations)

**Fields:**

- **`type`** (string, required): Coordinate system type. Currently supported: `"UTM"`, `"local"`, `"WGS84"`

- **`utm_zone`** (integer, optional): UTM zone number (1-60). Required if `type` is `"UTM"`.

- **`utm_hemisphere`** (string, optional): Hemisphere designator: `"N"` (northern) or `"S"` (southern). Required if `type` is `"UTM"`.

- **`scene_center`** (array[3], optional): Reference point for coordinate system `[x, y, z]`
  - All coordinates in the file (poses, ground correspondences) are expressed as **offsets** from this center
  - Stored in the **absolute** coordinate system (e.g., actual UTM coordinates)
  - Critical for numerical stability when using float32 precision with large UTM coordinates
  - If omitted, coordinates are assumed to be in absolute coordinate system

- **`epsg_code`** (integer, optional): EPSG code for the coordinate reference system (e.g., 32610 for UTM Zone 10N)

- **`notes`** (string, optional): Additional information about the coordinate system

**Why Scene Center?**

UTM coordinates are typically very large (e.g., ~500,000 m for easting, ~4,000,000 m for northing). Float32 precision (~7 decimal digits) cannot represent millimeter-scale changes at these magnitudes. By storing a scene center and expressing all coordinates as offsets, we work with smaller numbers (e.g., ±500 m) where float32 precision is sufficient.

**Coordinate Interpretation:**

```python
# If scene_center is present:
absolute_position = scene_center + relative_position_from_file

# If scene_center is absent:
absolute_position = position_from_file
```

**Example (UTM with Scene Center):**
```json
"coordinate_system": {
  "type": "UTM",
  "utm_zone": 10,
  "utm_hemisphere": "N",
  "epsg_code": 32610,
  "scene_center": [551630.75, 4180999.0, 300.0],
  "notes": "UTM Zone 10N, WGS84 datum. All coordinates relative to scene center for numerical stability."
}
```

**Example (UTM without Scene Center - Legacy):**
```json
"coordinate_system": {
  "type": "UTM",
  "utm_zone": 10,
  "utm_hemisphere": "N",
  "epsg_code": 32610
}
```

**Example (Local Coordinate System):**
```json
"coordinate_system": {
  "type": "local",
  "scene_center": [0.0, 0.0, 0.0],
  "notes": "Local coordinate system with arbitrary origin"
}
```

**Usage in Python:**

```python
# Reading coordinates
coord_sys = problem_data.get('coordinate_system', {})
scene_center = coord_sys.get('scene_center')

if scene_center is not None:
    # Coordinates are relative to scene center
    absolute_pose = np.array(scene_center) + np.array(relative_pose_from_file)
else:
    # Coordinates are absolute
    absolute_pose = np.array(pose_from_file)

# Converting to Lat/Lon (if UTM)
if coord_sys.get('type') == 'UTM':
    from pyproj import Proj, transform
    utm_zone = coord_sys['utm_zone']
    hemisphere = coord_sys['utm_hemisphere']
    proj_utm = Proj(proj='utm', zone=utm_zone, south=(hemisphere=='S'))
    proj_latlon = Proj(proj='latlong', datum='WGS84')
    lon, lat = transform(proj_utm, proj_latlon, absolute_pose[0], absolute_pose[1])
```

---

### `metadata` (object, required)

Contains descriptive information about the problem and its generation/optimization history.

**Fields:**

- **`problem_name`** (string, required): Unique identifier for this problem instance
- **`creation_time`** (string, required): ISO 8601 timestamp of when the problem was created
- **`last_modified`** (string, required): ISO 8601 timestamp of last modification
- **`num_cameras`** (integer, required): Number of camera poses in the problem
- **`num_ground_correspondences`** (integer, required): Count of ground control point correspondences
- **`num_image_correspondences`** (integer, required): Count of image-to-image correspondences
- **`description`** (string, optional): Human-readable description of the problem
- **`generation_parameters`** (object, optional): Parameters used to generate synthetic problems
  - `position_noise_std` (number): Standard deviation of position noise added (meters)
  - `orientation_noise_std` (number): Standard deviation of orientation noise added (radians)
  - `image_noise_std` (number): Standard deviation of pixel noise added to correspondences
  - `height_range` (number or null): Range for terrain height variation

**Example:**
```json
"metadata": {
  "problem_name": "aerial_survey_001",
  "creation_time": "2025-10-06T10:30:00.000000",
  "last_modified": "2025-10-06T12:45:30.000000",
  "num_cameras": 10,
  "num_ground_correspondences": 15,
  "num_image_correspondences": 180,
  "description": "Aerial survey of agricultural field with 10 overlapping images",
  "generation_parameters": {
    "position_noise_std": 5.0,
    "orientation_noise_std": 0.05,
    "image_noise_std": 1.0,
    "height_range": 50.0
  }
}
```

---

### `poses` (array of arrays, required)

Current camera poses to be optimized. Each pose is represented as a 6-element array: `[x, y, z, rx, ry, rz]`

- **Position** `[x, y, z]`: 3D position in world coordinates
  - If `coordinate_system.scene_center` is present: **relative offsets** from scene center (meters)
  - If `coordinate_system.scene_center` is absent: **absolute** coordinates (typically UTM meters)
  - `x`: Easting coordinate (or offset)
  - `y`: Northing coordinate (or offset)
  - `z`: Altitude above ground plane (or offset)
  
- **Orientation** `[rx, ry, rz]`: Rotation in axis-angle representation (radians)
  - The rotation vector direction defines the rotation axis
  - The vector magnitude defines the rotation angle
  - Converts to rotation matrix via Rodrigues' formula

**Important:** 
- For initial problems, these are the nominal/initial pose estimates
- After optimization, these are updated with the recovered/optimized poses
- This allows iterative refinement by running the solver multiple times

**Example (with scene center):**
```json
"coordinate_system": {
  "scene_center": [551630.75, 4180999.0, 300.0]
},
"poses": [
  [-500.0, 0.0, 0.0, 1.76, 1.76, 0.73],    # Absolute: [551130.75, 4180999.0, 300.0]
  [-400.0, 0.0, 0.0, 1.80, 1.69, 0.72],    # Absolute: [551230.75, 4180999.0, 300.0]
  [-300.0, 0.0, 0.0, 1.69, 1.78, 0.76]     # Absolute: [551330.75, 4180999.0, 300.0]
]
```

**Example (without scene center - legacy):**
```json
"poses": [
  [551130.75, 4180999.0, 300.0, 1.76, 1.76, 0.73],
  [551230.75, 4180999.0, 300.0, 1.80, 1.69, 0.72],
  [551330.75, 4180999.0, 300.0, 1.69, 1.78, 0.76]
]
```

### Alternative Orientation Encoding

For debugging and visualization purposes, an alternative orientation representation can be used alongside the standard axis-angle format. This uses explicit forward and up vectors to define the camera's coordinate system.

**Format:**
Instead of a 6-element array `[x, y, z, rx, ry, rz]`, use an object:
```json
{
  "position": [x, y, z],
  "orientation": {
    "forward": [fx, fy, fz],
    "up": [ux, uy, uz]
  }
}
```

**Orientation Vectors:**
- **`forward`** (array[3], required): Unit vector pointing in the direction the camera is looking
  - Typically points toward the scene (negative Z in camera coordinates)
  - Must be a unit vector (magnitude = 1.0)
  
- **`up`** (array[3], required): Unit vector pointing upward relative to the camera
  - Defines the "up" direction for the camera (positive Y in camera coordinates)
  - Must be a unit vector (magnitude = 1.0)
  - Should be approximately perpendicular to `forward`
  - The right vector is computed as: `right = forward × up` (cross product)

**Coordinate System:**
The camera's local coordinate system is defined as:
- **X-axis (right)**: `right = forward × up`
- **Y-axis (up)**: `up` (as provided)
- **Z-axis (forward)**: `forward` (as provided)

**Validation:**
- Both vectors must be unit vectors (magnitude ≈ 1.0, within tolerance)
- Vectors should not be parallel (cross product should not be zero vector)
- Right vector is computed and validated for orthogonality

**Example:**
```json
"poses": [
  {
    "position": [-500.0, 0.0, 0.0],
    "orientation": {
      "forward": [0.0, 0.0, -1.0],
      "up": [0.0, 1.0, 0.0]
    }
  },
  {
    "position": [-400.0, 0.0, 0.0],
    "orientation": {
      "forward": [0.1, 0.0, -0.995],
      "up": [0.0, 1.0, 0.0]
    }
  }
]
```

**Conversion Between Formats:**

Converting from forward/up to axis-angle:
```python
import numpy as np

def forward_up_to_axis_angle(forward, up):
    # Ensure vectors are unit vectors
    forward = np.array(forward) / np.linalg.norm(forward)
    up = np.array(up) / np.linalg.norm(up)
    
    # Compute right vector
    right = np.cross(forward, up)
    right = right / np.linalg.norm(right)
    
    # Recompute up to ensure orthogonality
    up = np.cross(right, forward)
    
    # Build rotation matrix (camera to world)
    R = np.column_stack([right, up, forward])
    
    # Convert to axis-angle using Rodrigues' formula
    from scipy.spatial.transform import Rotation
    r = Rotation.from_matrix(R)
    return r.as_rotvec()  # Returns [rx, ry, rz]
```

Converting from axis-angle to forward/up:
```python
def axis_angle_to_forward_up(axis_angle):
    from scipy.spatial.transform import Rotation
    r = Rotation.from_rotvec(axis_angle)
    R = r.as_matrix()
    
    # Extract camera coordinate axes
    right = R[:, 0]   # X-axis
    up = R[:, 1]      # Y-axis  
    forward = R[:, 2] # Z-axis
    
    return {
        "forward": forward.tolist(),
        "up": up.tolist()
    }
```

**When to Use Each Format:**
- **Axis-angle**: Preferred for optimization (compact, smooth gradients)
- **Forward/up vectors**: Better for debugging, visualization, and intuitive understanding
- **Mixed usage**: Files can contain both formats for the same pose data

---

### `ground_truth_poses` (array of arrays, optional)

Ground truth camera poses, if available. Uses the same format as `poses`.

**When Present:**
- Used for error analysis and performance evaluation
- Not used in the optimization process itself
- Enables computation of recovery accuracy metrics

**When Absent:**
- Field may be omitted or set to `null`
- Solver operates normally without ground truth
- Error metrics relative to ground truth are not computed

**Example:**
```json
"ground_truth_poses": [
  [551130.75, 4180999.0, 300.0, 1.76, 1.76, 0.73],
  [551230.75, 4180999.0, 300.0, 1.80, 1.69, 0.72]
]
```

Or when not available:
```json
"ground_truth_poses": null
```

---

### `image_paths` (array of strings, optional)

Paths to the actual image files corresponding to each camera pose.

**Format:**
- Array length must equal `num_cameras`
- Paths can be absolute or relative to the problem file
- Paths may reference images that don't exist locally (e.g., stored remotely)

**When Present:**
- Enables visualization and validation of correspondences
- Allows extraction of additional correspondences using feature matching

**When Absent:**
- Field may be omitted or set to `null`
- Solver operates normally using only the provided correspondences

**Example:**
```json
"image_paths": [
  "images/aerial_001.jpg",
  "images/aerial_002.jpg",
  "images/aerial_003.jpg",
  "/absolute/path/to/aerial_004.jpg",
  "https://remote.server/images/aerial_005.jpg"
]
```

Or when not available:
```json
"image_paths": null
```

---

### `overlapping_pairs` (array of arrays, optional)

Specifies which pairs of images are known (or expected) to overlap. This is used to optimize feature matching by avoiding expensive matching operations on image pairs that are known not to overlap.

**Format:**
- Array of 2-element arrays `[index1, index2]`
- Each pair specifies two image indices that overlap
- Indices are 0-based and refer to positions in the `poses` array
- Typically `index1 < index2` (but not required)
- May be omitted or `null` if overlap information is not available

**When Present:**
- Feature matching should only be performed on listed pairs
- Significantly reduces computational cost for large image sets
- Useful for aerial surveys with known flight paths
- Can be derived from GPS positions, flight plans, or previous analysis

**When Absent:**
- Field may be omitted or set to `null`
- Feature matching may need to test all possible pairs (O(N²))
- Or use heuristics to determine likely overlaps

**Constraints:**
- All indices must be in range `[0, num_cameras)`
- Pairs should represent actual or expected overlaps
- No duplicate pairs (though system should handle them gracefully)

**Usage Notes:**
- For sequential aerial surveys, typically includes adjacent pairs: `[[0,1], [1,2], [2,3], ...]`
- For grid patterns, may include more complex overlap patterns
- Can be conservative (include more pairs than strictly needed)
- Missing an overlapping pair may result in no correspondences for that pair

**Example (Sequential Survey):**
```json
"overlapping_pairs": [
  [0, 1],  // Image 0 overlaps with image 1
  [1, 2],  // Image 1 overlaps with image 2
  [2, 3],  // Image 2 overlaps with image 3
  [3, 4],
  [4, 5]
]
```

**Example (Grid Pattern with Side and Diagonal Overlaps):**
```json
"overlapping_pairs": [
  [0, 1], [1, 2],           // Row 1 horizontal
  [3, 4], [4, 5],           // Row 2 horizontal
  [0, 3], [1, 4], [2, 5],   // Vertical overlaps
  [0, 4], [1, 5]            // Diagonal overlaps
]
```

**Example (Dense Coverage - Multiple Overlaps per Image):**
```json
"overlapping_pairs": [
  [0, 1], [0, 2],           // Image 0 overlaps with 1, 2
  [1, 2], [1, 3],           // Image 1 overlaps with 0, 2, 3
  [2, 3], [2, 4],           // Image 2 overlaps with 1, 3, 4
  [3, 4]                    // Image 3 overlaps with 2, 4
]
```

**Computing from GPS/Poses:**
```python
def compute_overlapping_pairs(poses, overlap_distance=150.0):
    """Compute overlapping pairs based on position proximity."""
    overlapping_pairs = []
    num_cameras = len(poses)
    
    for i in range(num_cameras):
        for j in range(i + 1, num_cameras):
            pos_i = poses[i][:3]
            pos_j = poses[j][:3]
            distance = np.linalg.norm(pos_i - pos_j)
            
            if distance < overlap_distance:
                overlapping_pairs.append([i, j])
    
    return overlapping_pairs
```

**Using in Feature Matching:**
```python
# Load problem
data = load_problem("problem.json")
overlapping_pairs = data.get('overlapping_pairs')

if overlapping_pairs:
    # Only match specified pairs
    for idx1, idx2 in overlapping_pairs:
        img1 = load_image(data['image_paths'][idx1])
        img2 = load_image(data['image_paths'][idx2])
        matches = run_matcher(img1, img2)
        # Process matches...
else:
    # Match all pairs (or use heuristic)
    for i in range(len(data['poses'])):
        for j in range(i + 1, len(data['poses'])):
            # Match pair (i, j)...
```

---

### `masked_ground_correspondence_images` (array of integers, optional)

List of image indices whose ground correspondences should be excluded from optimization.

**Purpose:** 
- Allows selective exclusion of GCPs from specific images during optimization
- Masked GCPs remain in the file and have error metrics computed
- They just don't contribute to the loss function (gradient descent)
- Useful for debugging, outlier exclusion, or iterative refinement

**Format:**
- Array of image indices (0-based)
- Each index refers to an image whose ALL ground correspondences will be masked
- Empty array or omitted field means no GCPs are masked

**Example:**
```json
"masked_ground_correspondence_images": [0, 3, 5]
```

This would mask all GCPs from images 0, 3, and 5 during optimization.

**Usage Notes:**
- Masked GCPs still have `projected_pixel`, `backprojected_point`, and `height_agnostic_backprojected_point` computed
- Error metrics are calculated for masked GCPs for diagnostic purposes
- The optimization simply ignores them when computing gradients

---

### `ground_correspondences` (array of objects, required)

Ground control points that link image pixels to known 3D world coordinates.

**Each correspondence object contains:**

- **`world_point`** (array[3], required): 3D coordinates in world space `[x, y, z]`
  - If `coordinate_system.scene_center` is present: **relative offsets** from scene center
  - If `coordinate_system.scene_center` is absent: **absolute** coordinates
  - `x`: Easting (meters or offset)
  - `y`: Northing (meters or offset)
  - `z`: Height above ground plane (meters or offset)
  
- **`image_index`** (integer, required): Index of the camera/image (0-based)

- **`pixel`** (array[2], required): Pixel coordinates in the image `[u, v]`
  - `u`: Horizontal pixel coordinate (0 at left edge)
  - `v`: Vertical pixel coordinate (0 at top edge)
  
- **`confidence`** (number, optional): Confidence score in range [0, 1]
  - Higher values indicate more reliable correspondences
  - Can be used for weighted optimization (future feature)

- **`projected_pixel`** (array[2], optional): Where the 3D world point projects to given the current camera pose `[u_proj, v_proj]`
  - Computed as: project(world_point, current_pose)
  - Useful for visualizing reprojection error
  - Difference between `pixel` and `projected_pixel` shows the positional error
  - Only present after optimization or when explicitly computed

- **`backprojected_point`** (array[3], optional): 3D position where the pixel ray intersects the horizontal plane at the world point's height `[x_bp, y_bp, z_bp]`
  - Computed by: backproject pixel ray from current pose to plane at z = world_point[2]
  - Shows where the observed pixel "thinks" the point is in 3D space
  - Useful for analyzing pose errors and triangulation quality
  - Only present after optimization or when explicitly computed
  - Note: `z_bp` should equal `world_point[2]` by construction

- **`height_agnostic_backprojected_point`** (array[3], optional): 3D position of the closest point between the pixel ray and a vertical ray through the world point's x,y position `[x_hab, y_hab, z_hab]`
  - Computed by: find closest point between pixel ray and vertical ray at x=world_point[0], y=world_point[1]
  - Useful for isolating errors caused by incorrect terrain height data
  - If x,y position is correct but z (height) is wrong, this point will be very close to world_point in x,y
  - Difference in z between this point and world_point indicates height estimation error
  - Only present after optimization or when explicitly computed
  - Note: By construction, `x_hab` ≈ `world_point[0]` and `y_hab` ≈ `world_point[1]` if horizontal position is accurate

**Constraints:**
- All `image_index` values must be in range `[0, num_cameras)`
- Pixel coordinates should be within image bounds
- May be an empty array `[]` if no ground control points are available

**Example (minimal):**
```json
"ground_correspondences": [
  {
    "world_point": [551885.52, 4181338.01, 5.60],
    "image_index": 8,
    "pixel": [4982.82, 341.75],
    "confidence": 0.95
  },
  {
    "world_point": [551352.09, 4181186.76, 14.20],
    "image_index": 3,
    "pixel": [1644.13, 364.82]
  }
]
```

**Example (with projection and backprojection):**
```json
"ground_correspondences": [
  {
    "world_point": [551885.52, 4181338.01, 5.60],
    "image_index": 8,
    "pixel": [4982.82, 341.75],
    "confidence": 0.95,
    "projected_pixel": [4985.31, 342.18],
    "backprojected_point": [551883.15, 4181336.42, 5.60],
    "height_agnostic_backprojected_point": [551885.48, 4181337.95, 8.23]
  },
  {
    "world_point": [551352.09, 4181186.76, 14.20],
    "image_index": 3,
    "pixel": [1644.13, 364.82],
    "projected_pixel": [1642.89, 365.05],
    "backprojected_point": [551351.23, 4181187.88, 14.20],
    "height_agnostic_backprojected_point": [551352.11, 4181186.82, 16.45]
  }
]
```

**Usage Examples:**

Computing reprojection error:
```python
for corr in ground_correspondences:
    if 'projected_pixel' in corr:
        observed = np.array(corr['pixel'])
        projected = np.array(corr['projected_pixel'])
        reprojection_error = np.linalg.norm(projected - observed)
        print(f"Reprojection error: {reprojection_error:.2f} pixels")
```

Analyzing 3D position errors:
```python
for corr in ground_correspondences:
    if 'backprojected_point' in corr:
        true_3d = np.array(corr['world_point'])
        observed_3d = np.array(corr['backprojected_point'])
        position_error = np.linalg.norm(true_3d - observed_3d)
        print(f"3D position error: {position_error:.2f} meters")
```

Analyzing height-agnostic errors (isolates terrain height errors):
```python
for corr in ground_correspondences:
    if 'height_agnostic_backprojected_point' in corr:
        true_3d = np.array(corr['world_point'])
        hab_point = np.array(corr['height_agnostic_backprojected_point'])
        
        # Horizontal (x,y) error
        horizontal_error = np.linalg.norm(true_3d[:2] - hab_point[:2])
        
        # Height (z) error
        height_error = abs(true_3d[2] - hab_point[2])
        
        # Total 3D error
        total_error = np.linalg.norm(true_3d - hab_point)
        
        print(f"Horizontal error: {horizontal_error:.2f} m, "
              f"Height error: {height_error:.2f} m, "
              f"Total: {total_error:.2f} m")
```

Visualizing errors:
```python
import matplotlib.pyplot as plt

# Extract errors
reprojection_errors = []
position_errors = []

for corr in ground_correspondences:
    if 'projected_pixel' in corr and 'backprojected_point' in corr:
        # Reprojection error (2D, in pixels)
        observed_px = np.array(corr['pixel'])
        projected_px = np.array(corr['projected_pixel'])
        reprojection_errors.append(np.linalg.norm(projected_px - observed_px))
        
        # Position error (3D, in meters)
        true_3d = np.array(corr['world_point'])
        observed_3d = np.array(corr['backprojected_point'])
        position_errors.append(np.linalg.norm(true_3d - observed_3d))

# Plot histogram
fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 4))
ax1.hist(reprojection_errors, bins=20)
ax1.set_xlabel('Reprojection Error (pixels)')
ax1.set_ylabel('Count')
ax2.hist(position_errors, bins=20)
ax2.set_xlabel('3D Position Error (meters)')
ax2.set_ylabel('Count')
plt.show()
```

---

### `image_correspondences` (array of objects, required)

Feature correspondences between pairs of overlapping images.

**Each correspondence object contains:**

- **`image_index1`** (integer, required): Index of first camera/image (0-based)

- **`pixel1`** (array[2], required): Pixel coordinates in first image `[u1, v1]`

- **`image_index2`** (integer, required): Index of second camera/image (0-based)

- **`pixel2`** (array[2], required): Pixel coordinates in second image `[u2, v2]`

- **`confidence`** (number, optional): Match confidence score in range [0, 1]

- **`descriptor_distance`** (number, optional): Feature descriptor distance metric
  - Lower values indicate better matches
  - Useful for filtering outliers

- **`is_inlier`** (boolean, optional): Whether this correspondence was used in optimization (not flagged as outlier)
  - `true`: Correspondence was used for optimization (passed outlier rejection)
  - `false`: Correspondence was excluded as an outlier (top 10% worst errors)
  - Only present after optimization with robust loss enabled
  - Useful for quality control and understanding which matches were problematic

- **`closest_epipolar_point1`** (array[2], optional): Closest point on the epipolar line in image 1 to pixel1 `[u_epi1, v_epi1]`
  - The point on the epipolar line in image 1 that is closest to the observed pixel1
  - Shows where pixel1 "should" be given pixel2 and the current camera poses
  - Distance to pixel1 shows the epipolar error in image 1
  - Useful for visualizing the direction and magnitude of matching errors
  - Only present after optimization or when explicitly computed

- **`closest_epipolar_point2`** (array[2], optional): Closest point on the epipolar line in image 2 to pixel2 `[u_epi2, v_epi2]`
  - The point on the epipolar line in image 2 that is closest to the observed pixel2
  - Shows where pixel2 "should" be given pixel1 and the current camera poses
  - Distance to pixel2 shows the epipolar error in image 2
  - Useful for visualizing the direction and magnitude of matching errors
  - Only present after optimization or when explicitly computed

- **`triangulated_point`** (array[3], optional): Estimated 3D world position of the matched point `[x, y, z]`
  - Computed by triangulating from the two pixel observations and camera poses
  - Represents the best estimate of where the 3D point is in world space
  - If coordinate system has a scene_center, this is relative to that center
  - Uses midpoint of closest approach between the two rays
  - Useful for visualizing the 3D structure of matched points
  - Can be used to assess triangulation quality by reprojecting back to both images
  - Only present after optimization or when explicitly computed

**Constraints:**
- All `image_index1` and `image_index2` must be in range `[0, num_cameras)`
- Typically `image_index1 < image_index2` (but not required)
- Pixel coordinates should be within respective image bounds
- May be an empty array `[]` if no image correspondences are available

**Physical Interpretation:**
Both pixels should observe the same 3D point in the scene. The epipolar constraint requires that the 3D point, both camera centers, and both image observations are coplanar.

**Example (minimal):**
```json
"image_correspondences": [
  {
    "image_index1": 0,
    "pixel1": [4037.0, 5303.0],
    "image_index2": 1,
    "pixel2": [3778.0, 1724.0],
    "confidence": 0.92,
    "descriptor_distance": 12.5
  },
  {
    "image_index1": 1,
    "pixel1": [2166.0, 5481.0],
    "image_index2": 2,
    "pixel2": [1730.0, 1657.0]
  }
]
```

**Example (with epipolar error analysis and triangulation):**
```json
"image_correspondences": [
  {
    "image_index1": 0,
    "pixel1": [4037.0, 5303.0],
    "image_index2": 1,
    "pixel2": [3778.0, 1724.0],
    "confidence": 0.92,
    "descriptor_distance": 12.5,
    "is_inlier": true,
    "closest_epipolar_point1": [4038.15, 5302.08],
    "closest_epipolar_point2": [3779.15, 1723.08],
    "triangulated_point": [125.32, 248.67, -12.45]
  },
  {
    "image_index1": 1,
    "pixel1": [2166.0, 5481.0],
    "image_index2": 2,
    "pixel2": [1730.0, 1657.0],
    "is_inlier": false,
    "closest_epipolar_point1": [2150.32, 5465.18],
    "closest_epipolar_point2": [1698.32, 1632.18],
    "triangulated_point": [89.15, 312.89, -8.92]
  }
]
```

**Usage Examples:**

Analyzing epipolar errors:
```python
import numpy as np

# Compute epipolar errors from closest points
inlier_errors_1 = []
inlier_errors_2 = []
outlier_errors_1 = []
outlier_errors_2 = []

for corr in image_correspondences:
    if 'closest_epipolar_point1' in corr and 'closest_epipolar_point2' in corr:
        # Compute errors in both images
        error1 = np.linalg.norm(np.array(corr['pixel1']) - np.array(corr['closest_epipolar_point1']))
        error2 = np.linalg.norm(np.array(corr['pixel2']) - np.array(corr['closest_epipolar_point2']))
        
        if corr.get('is_inlier', True):
            inlier_errors_1.append(error1)
            inlier_errors_2.append(error2)
        else:
            outlier_errors_1.append(error1)
            outlier_errors_2.append(error2)

print(f"Inlier errors: image1 mean={np.mean(inlier_errors_1):.2f} px, image2 mean={np.mean(inlier_errors_2):.2f} px")
print(f"Outlier errors: image1 mean={np.mean(outlier_errors_1):.2f} px, image2 mean={np.mean(outlier_errors_2):.2f} px")
print(f"Outlier rate: {len(outlier_errors_1)}/{len(inlier_errors_1)+len(outlier_errors_1)} = {100*len(outlier_errors_1)/(len(inlier_errors_1)+len(outlier_errors_1)):.1f}%")
```

Visualizing epipolar errors on images:
```python
import cv2
import numpy as np

# Load both images
img1 = cv2.imread('image_001.jpg')
img2 = cv2.imread('image_002.jpg')

for corr in image_correspondences:
    if corr['image_index1'] == 0 and corr['image_index2'] == 1:  # Example pair
        pixel1 = tuple(map(int, corr['pixel1']))
        pixel2 = tuple(map(int, corr['pixel2']))
        closest_epi1 = tuple(map(int, corr['closest_epipolar_point1']))
        closest_epi2 = tuple(map(int, corr['closest_epipolar_point2']))
        
        # Color based on inlier status
        color = (0, 255, 0) if corr.get('is_inlier', True) else (0, 0, 255)
        
        # Draw on image 1
        cv2.circle(img1, pixel1, 5, color, -1)
        cv2.circle(img1, closest_epi1, 3, (255, 255, 0), -1)
        cv2.line(img1, pixel1, closest_epi1, color, 1)
        
        # Draw on image 2
        cv2.circle(img2, pixel2, 5, color, -1)
        cv2.circle(img2, closest_epi2, 3, (255, 255, 0), -1)
        cv2.line(img2, pixel2, closest_epi2, color, 1)

cv2.imshow('Epipolar Errors - Image 1', img1)
cv2.imshow('Epipolar Errors - Image 2', img2)
cv2.waitKey(0)
```

Identifying problematic correspondences:
```python
# Find correspondences with large epipolar errors
problematic_corrs = []

for corr in image_correspondences:
    if 'closest_epipolar_point1' in corr and 'closest_epipolar_point2' in corr:
        # Compute errors in both images
        error1 = np.linalg.norm(np.array(corr['pixel1']) - np.array(corr['closest_epipolar_point1']))
        error2 = np.linalg.norm(np.array(corr['pixel2']) - np.array(corr['closest_epipolar_point2']))
        max_error = max(error1, error2)
        
        if max_error > 10.0:
            problematic_corrs.append({
                'image_pair': (corr['image_index1'], corr['image_index2']),
                'error1': error1,
                'error2': error2,
                'max_error': max_error,
                'is_inlier': corr.get('is_inlier', True),
                'pixel1': corr['pixel1'],
                'pixel2': corr['pixel2']
            })

# Sort by maximum error
problematic_corrs.sort(key=lambda x: x['max_error'], reverse=True)

print(f"Top 10 worst correspondences:")
for i, corr in enumerate(problematic_corrs[:10], 1):
    print(f"{i}. Images {corr['image_pair']}: error1={corr['error1']:.2f} px, error2={corr['error2']:.2f} px "
          f"({'inlier' if corr['is_inlier'] else 'OUTLIER'})")
```

Verifying triangulation quality:
```python
from camera_model import project_point  # Your projection function

# Verify triangulation quality by reprojecting
reprojection_errors = []

for corr in image_correspondences:
    if 'triangulated_point' in corr:
        point_3d = np.array(corr['triangulated_point'])
        
        # Get camera poses
        pose1 = poses[corr['image_index1']]
        pose2 = poses[corr['image_index2']]
        
        # Reproject to both images
        reproj_pixel1 = project_point(point_3d, pose1, fx, fy, cx, cy)
        reproj_pixel2 = project_point(point_3d, pose2, fx, fy, cx, cy)
        
        # Compare to observed pixels
        pixel1 = np.array(corr['pixel1'])
        pixel2 = np.array(corr['pixel2'])
        
        reproj_error1 = np.linalg.norm(reproj_pixel1 - pixel1)
        reproj_error2 = np.linalg.norm(reproj_pixel2 - pixel2)
        
        reprojection_errors.append({
            'point_3d': point_3d,
            'error1': reproj_error1,
            'error2': reproj_error2,
            'max_error': max(reproj_error1, reproj_error2)
        })

# Print statistics
errors = np.array([r['max_error'] for r in reprojection_errors])
print(f"Triangulation reprojection errors:")
print(f"  Mean: {np.mean(errors):.2f} px")
print(f"  Median: {np.median(errors):.2f} px")
print(f"  Max: {np.max(errors):.2f} px")
```

Visualizing 3D structure:
```python
import matplotlib.pyplot as plt
from mpl_toolkits.mplot3d import Axes3D

# Extract triangulated points
points_3d = []
inlier_status = []

for corr in image_correspondences:
    if 'triangulated_point' in corr:
        points_3d.append(corr['triangulated_point'])
        inlier_status.append(corr.get('is_inlier', True))

points_3d = np.array(points_3d)
inlier_status = np.array(inlier_status)

# Plot 3D structure
fig = plt.figure(figsize=(12, 8))
ax = fig.add_subplot(111, projection='3d')

# Plot inliers in green, outliers in red
inliers = points_3d[inlier_status]
outliers = points_3d[~inlier_status]

ax.scatter(inliers[:, 0], inliers[:, 1], inliers[:, 2], 
          c='green', marker='o', s=10, label='Inliers', alpha=0.6)
if len(outliers) > 0:
    ax.scatter(outliers[:, 0], outliers[:, 1], outliers[:, 2],
              c='red', marker='x', s=20, label='Outliers')

# Plot camera positions
camera_positions = poses[:, :3]  # Assuming poses are [x, y, z, rx, ry, rz]
ax.scatter(camera_positions[:, 0], camera_positions[:, 1], camera_positions[:, 2],
          c='blue', marker='^', s=100, label='Cameras')

ax.set_xlabel('X (m)')
ax.set_ylabel('Y (m)')
ax.set_zlabel('Z (m)')
ax.legend()
plt.title('Triangulated 3D Points from Image Correspondences')
plt.show()
```

---

### `optimization_history` (array of objects, optional)

Records the history of optimization runs performed on this problem. Each time the solver is run, a new entry is appended.

**Each history entry contains:**

- **`timestamp`** (string, required): ISO 8601 timestamp when optimization was run

- **`optimizer_parameters`** (object, required): Parameters used for this optimization run
  - `optimiser_type` (string): Optimizer algorithm (e.g., "adam", "lbfgs")
  - `lr` (number): Learning rate
  - `pose_position_weight` (number): Weight for position prior loss
  - `pose_orientation_weight` (number): Weight for orientation prior loss
  - `ground_corr_weight` (number): Weight for ground correspondence loss
  - `img_corr_weight` (number): Weight for image correspondence loss
  - `constant_velocity_weight` (number): Weight for constant velocity prior
  - `max_iters` (integer): Maximum optimization iterations

- **`losses`** (object, required): Final loss values after optimization
  - `total` (number): Total weighted loss
  - `position` (number): Position prior loss component
  - `orientation` (number): Orientation prior loss component
  - `ground_correspondence` (number): Ground control point reprojection error
  - `image_correspondence` (number): Epipolar/coplanarity constraint error
  - `constant_velocity` (number): Constant velocity smoothness prior

- **`metrics`** (object, optional): Performance metrics (computed when ground truth is available)
  - **`position_errors`** (object):
    - `mean` (number): Mean position error (meters)
    - `median` (number): Median position error (meters)
    - `max` (number): Maximum position error (meters)
    - `rmse` (number): Root mean square error (meters)
  - **`orientation_errors`** (object):
    - `mean` (number): Mean orientation error (radians)
    - `median` (number): Median orientation error (radians)  
    - `max` (number): Maximum orientation error (radians)
  - **`footprint_analysis`** (object):
    - `recovered_area` (number): Total area covered by recovered camera footprints (m²)
    - `ground_truth_area` (number): Total area covered by ground truth footprints (m²)
    - `iou` (number): Intersection over union between recovered and ground truth footprints

- **`convergence_info`** (object, optional): Information about optimization convergence
  - `converged` (boolean): Whether optimization converged
  - `num_iterations` (integer): Actual number of iterations performed
  - `final_gradient_norm` (number): Norm of gradient at final iteration
  - `computation_time_seconds` (number): Wall-clock time for optimization

**Example:**
```json
"optimization_history": [
  {
    "timestamp": "2025-10-06T12:00:00.000000",
    "optimizer_parameters": {
      "optimiser_type": "adam",
      "lr": 0.01,
      "pose_position_weight": 1.0,
      "pose_orientation_weight": 1.0,
      "ground_corr_weight": 1.0,
      "img_corr_weight": 1000000.0,
      "constant_velocity_weight": 1000.0,
      "max_iters": 10000
    },
    "losses": {
      "total": 216.744,
      "position": 5.368,
      "orientation": 7.512,
      "ground_correspondence": 9.325,
      "image_correspondence": 0.000194,
      "constant_velocity": 0.000992
    },
    "metrics": {
      "position_errors": {
        "mean": 1.308,
        "median": 1.213,
        "max": 3.856,
        "rmse": 1.445
      },
      "footprint_analysis": {
        "recovered_area": 626642.18,
        "ground_truth_area": 625037.72,
        "iou": 0.9944
      }
    },
    "convergence_info": {
      "converged": true,
      "num_iterations": 10000,
      "computation_time_seconds": 45.3
    }
  }
]
```

---

## Usage Examples

### Example 1: Creating an Initial Problem

```json
{
  "format_version": "1.0",
  "metadata": {
    "problem_name": "bridge_inspection",
    "creation_time": "2025-10-06T10:00:00.000000",
    "last_modified": "2025-10-06T10:00:00.000000",
    "num_cameras": 5,
    "num_ground_correspondences": 8,
    "num_image_correspondences": 40,
    "description": "Bridge inspection with GPS-initialized poses"
  },
  "poses": [
    [100.0, 200.0, 50.0, 0.0, 1.57, 0.0],
    [110.0, 200.0, 50.0, 0.0, 1.57, 0.0],
    [120.0, 200.0, 50.0, 0.0, 1.57, 0.0],
    [130.0, 200.0, 50.0, 0.0, 1.57, 0.0],
    [140.0, 200.0, 50.0, 0.0, 1.57, 0.0]
  ],
  "ground_truth_poses": null,
  "image_paths": [
    "images/img_001.jpg",
    "images/img_002.jpg",
    "images/img_003.jpg",
    "images/img_004.jpg",
    "images/img_005.jpg"
  ],
  "ground_correspondences": [ ... ],
  "image_correspondences": [ ... ]
}
```

### Example 2: After First Optimization

After running the solver, the same file is updated with:
- Updated `poses` (now contains optimized values)
- Updated `last_modified` timestamp
- New entry in `optimization_history`

```json
{
  "format_version": "1.0",
  "metadata": {
    "problem_name": "bridge_inspection",
    "creation_time": "2025-10-06T10:00:00.000000",
    "last_modified": "2025-10-06T11:30:00.000000",
    "num_cameras": 5,
    ...
  },
  "poses": [
    [100.23, 200.15, 50.02, 0.01, 1.56, -0.02],
    [110.18, 200.12, 50.01, 0.00, 1.57, -0.01],
    ...
  ],
  ...
  "optimization_history": [
    {
      "timestamp": "2025-10-06T11:30:00.000000",
      "optimizer_parameters": { ... },
      "losses": { ... },
      "metrics": { ... }
    }
  ]
}
```

### Example 3: Using Forward/Up Vector Format

For debugging and visualization, you can use the more intuitive forward/up vector format:

```json
{
  "format_version": "1.0",
  "metadata": {
    "problem_name": "debug_survey",
    "creation_time": "2025-01-15T14:00:00.000000",
    "last_modified": "2025-01-15T14:00:00.000000",
    "num_cameras": 3,
    "num_ground_correspondences": 5,
    "num_image_correspondences": 20,
    "description": "Debug survey with forward/up orientation vectors"
  },
  "poses": [
    {
      "position": [100.0, 200.0, 50.0],
      "orientation": {
        "forward": [0.0, 0.0, -1.0],
        "up": [0.0, 1.0, 0.0]
      }
    },
    {
      "position": [110.0, 200.0, 50.0],
      "orientation": {
        "forward": [0.1, 0.0, -0.995],
        "up": [0.0, 1.0, 0.0]
      }
    },
    {
      "position": [120.0, 200.0, 50.0],
      "orientation": {
        "forward": [0.2, 0.0, -0.98],
        "up": [0.0, 1.0, 0.0]
      }
    }
  ],
  "ground_truth_poses": null,
  "image_paths": null,
  "ground_correspondences": [ ... ],
  "image_correspondences": [ ... ]
}
```

### Example 4: Iterative Refinement

You can continue optimizing by running the solver again on the output file. Each run appends to the history:

```bash
# First optimization
python solve_problem.py --input problem.json --output problem.json --iters 5000

# Second optimization with different parameters
python solve_problem.py --input problem.json --output problem.json --iters 5000 --img-weight 2000000

# History now contains two entries showing the progression
```

---

## Validation Rules

When loading a file, the following validation should be performed:

1. **Required Fields**: `format_version`, `metadata`, `poses`, `ground_correspondences`, `image_correspondences` must be present

2. **Array Lengths**:
   - `len(poses)` must equal `metadata.num_cameras`
   - `len(ground_truth_poses)` (if present) must equal `metadata.num_cameras`
   - `len(image_paths)` (if present) must equal `metadata.num_cameras`
   - `len(ground_correspondences)` must equal `metadata.num_ground_correspondences`
   - `len(image_correspondences)` must equal `metadata.num_image_correspondences`

3. **Pose Format**: Each pose must be either:
   - Array of length 6: `[x, y, z, rx, ry, rz]` (axis-angle format)
   - Object with position and orientation: `{"position": [x, y, z], "orientation": {"forward": [fx, fy, fz], "up": [ux, uy, uz]}}`

4. **Index Bounds**:
   - All `image_index` in ground correspondences must be in `[0, num_cameras)`
   - All `image_index1` and `image_index2` in image correspondences must be in `[0, num_cameras)`

5. **Correspondence Format**:
   - Ground correspondences: must have `world_point` (length 3), `image_index`, `pixel` (length 2)
     - Optional fields: `confidence`, `projected_pixel` (length 2), `backprojected_point` (length 3), `height_agnostic_backprojected_point` (length 3)
   - Image correspondences: must have `image_index1`, `pixel1` (length 2), `image_index2`, `pixel2` (length 2)
     - Optional fields: `confidence`, `descriptor_distance`, `is_inlier` (boolean), `closest_epipolar_point1` (length 2), `closest_epipolar_point2` (length 2), `triangulated_point` (length 3)

6. **Orientation Vector Validation** (when using forward/up format):
   - `forward` and `up` vectors must be arrays of length 3
   - Both vectors must be unit vectors (magnitude ≈ 1.0, tolerance: ±0.001)
   - Vectors must not be parallel (cross product magnitude > 0.001)
   - Right vector is computed as `right = forward × up` and validated for orthogonality

---

## Backward Compatibility

For backward compatibility with older format versions:

### Legacy Input Format
Files with `true_poses` and `nominal_poses` fields (old format) are automatically converted:
- `nominal_poses` → `poses`
- `true_poses` → `ground_truth_poses`
- Add `format_version` field
- Add required metadata fields with defaults

### Legacy Output
To generate separate results file in old format (deprecated):
```bash
python solve_problem.py --input problem.json --output-legacy results.json
```

---

## Camera Intrinsics

Camera intrinsic parameters (focal length, principal point, sensor size) are loaded from a `.env` file in the project root. These are not stored in the problem file since they're typically constant for a given camera system.

**Required .env variables:**
```
FOCAL_LENGTH=0.035          # meters
SENSOR_WIDTH=0.036          # meters  
SENSOR_HEIGHT=0.024         # meters
IMAGE_WIDTH=9504            # pixels
IMAGE_HEIGHT=6336           # pixels
PRINCIPAL_POINT_X=4752.0    # pixels
PRINCIPAL_POINT_Y=3168.0    # pixels
```

---

## Change History

### Version 1.2 (2025-01-XX)
- Adds optional diagnostic fields to **ground correspondences**:
  - `projected_pixel`: Shows where 3D world point projects to given current camera pose
  - `backprojected_point`: Shows 3D position where pixel ray intersects height plane
  - `height_agnostic_backprojected_point`: Isolates errors caused by incorrect terrain height data
  - Enables direct visualization of reprojection errors and terrain height issues
- Adds optional diagnostic fields to **image correspondences**:
  - `is_inlier`: Indicates if correspondence was used in optimization (not flagged as outlier)
  - `closest_epipolar_point1`: Point on epipolar line in image 1 closest to pixel1
  - `closest_epipolar_point2`: Point on epipolar line in image 2 closest to pixel2
  - `triangulated_point`: Estimated 3D world position computed by triangulating from both views
  - Enables quality control, outlier identification, and 3D structure visualization
- Adds `masked_ground_correspondence_images` field:
  - Array of image indices whose GCPs should be excluded from optimization
  - Masked GCPs still have error metrics computed
  - Useful for debugging and iterative refinement
- All diagnostic fields automatically computed and saved during optimization
- Includes comprehensive usage examples for error analysis and visualization

### Version 1.1 (2025-01-XX)
- Adds alternative orientation encoding using forward/up vectors
- Provides conversion functions between axis-angle and forward/up formats
- Enhances debugging and visualization capabilities
- Maintains backward compatibility with axis-angle format

### Version 1.0 (2025-10-06)
- Initial unified format specification
- Replaces separate input/output formats
- Adds support for iterative optimization
- Adds optimization history tracking
- Makes ground truth and image paths optional

