# Camera Projection Precision Fix

## Problem
The camera pose solver had a precision error of approximately **8.7 meters** when projecting ground control points (GCPs) from world coordinates to camera coordinates. A test case with a GCP placed 100m directly ahead of a camera was projecting to `[-8.69, 0.17, 99.62]` instead of the expected `[0, 0, 100]` in camera coordinates.

## Root Cause
The `project_point()` function in `solver/camera_pose_optimiser.py` was using an **incorrect matrix transformation**:

```python
# WRONG (line 61):
cam = (cam_rot @ rel.T).T  # Equivalent to: rel @ cam_rot.T
```

The rotation matrix `cam_rot` from `axis_angle_to_matrix()` is a **Camera-to-World (C2W)** transformation matrix. To transform a point from world coordinates to camera coordinates, we need to apply the rotation matrix correctly:

- World to Camera: `cam = rel @ cam_rot` where `cam_rot` is C2W
- This is equivalent to: `cam = C2W.T @ rel` (matrix-vector multiplication)

The old code was doing `rel @ cam_rot.T` which is equivalent to `C2W @ rel` - the wrong transformation!

## The Fix
Changed line 60-61 in `solver/camera_pose_optimiser.py` from:

```python
#cam = rel @ cam_rot
cam = (cam_rot @ rel.T).T  # [B, 3]
```

To:

```python
cam = rel @ cam_rot  # [B, 3]  - FIXED: correct transformation
# OLD (WRONG): cam = (cam_rot @ rel.T).T
```

The correct line was already there but commented out - it just needed to be uncommented!

## Results
After the fix, the test case shows:
- **Before**: GCP at `[-8.6891, 0.1683, 99.6216]` → **8.7m error**
- **After**: GCP at `[-9.5367e-07, -1.1444e-05, 1.0000e+02]` → **0.00001m error** (10 microns!)

This is a **reduction of 6 orders of magnitude** in error, from 8.7 meters to 0.01 millimeters.

## Technical Details

### Coordinate System Convention
The solver uses the following conventions:
1. Camera coordinate system: right-handed with +X (right), +Y (up), +Z (forward/viewing direction)
2. Rotation matrices are stored as Camera-to-World (C2W) transformations
3. The columns of C2W represent the camera axes in world coordinates:
   - Column 0: camera +X (right) in world coords
   - Column 1: camera +Y (up) in world coords  
   - Column 2: camera +Z (forward) in world coords

### Transformation Math
For a point at position `P_world` and camera at `C_world`:

```
P_cam = C2W.T @ (P_world - C_world)
```

In batch operations with row vectors:
```
P_cam = (P_world - C_world) @ C2W
```

This is exactly what the fixed code now does!

### Why the Old Code Was Wrong
The old code did `(C2W @ rel.T).T = rel @ C2W.T`, which applies `C2W.T` (World-to-Camera) but then transposes again, effectively applying `C2W` (Camera-to-World) to a world-space point - the opposite of what we want!

## Additional Notes

### Forward Vector Negation
The conversion functions `forward_up_to_axis_angle()` and `axis_angle_to_forward_up()` in `solve_problem.py` have some forward vector negation logic (lines 81, 104-105) combined with handedness checks. While this initially appeared to be a bug, the determinant check (lines 101-105) actually corrects any issues by double-negating when needed, so the final rotation matrix is correct. The ONLY bug was in the projection code.

### Test Files
Three test scripts were created to diagnose this issue:
- `test_rotation_precision.py`: Initial investigation showing the rotation matrix convention
- `test_conversion_symmetry.py`: Analysis of forward/up conversion symmetry
- `verify_fix.py`: Verification of the projection fix
- `test_both_bugs.py`: Combined testing showing the 8.7m error matches observation

These can be deleted after review.

## Impact
This fix improves the accuracy of:
1. Ground correspondence reprojection error calculations
2. Camera pose optimization convergence
3. Any geometric calculations depending on camera projections

The error reduction from 8.7m to 0.01mm means the solver can now accurately optimize camera poses for precision surveying applications.





