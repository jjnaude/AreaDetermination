import os
import numpy as np
from dotenv import load_dotenv
from scipy.spatial.transform import Rotation as R
from scipy.optimize import minimize
import cv2
from simulate_trajectory import poses as camera_poses
from terrain import generate_utm_grid, utm_to_latlon, download_srtm, get_elevations
from camera_model import build_camera_matrix
from projection import project_and_filter_visible
from correspondence import process_all_pairs
from reconstruction import decompose_homographies, get_image_corners, cast_corners_to_plane, plot_footprints
import matplotlib.pyplot as plt
import time

#Set numpy random seed based on time
np.random.seed(int(time.time()))    

# --- Helper: Closest Point Between Two Rays ---
def closest_point_between_rays(o1, d1, o2, d2):
    d1 = d1 / np.linalg.norm(d1)
    d2 = d2 / np.linalg.norm(d2)
    cross = np.cross(d1, d2)
    denom = np.linalg.norm(cross)**2
    if denom < 1e-8:
        return (o1 + o2) / 2
    t = o2 - o1
    t1 = np.linalg.det(np.stack([t, d2, cross], axis=0)) / denom
    t2 = np.linalg.det(np.stack([t, d1, cross], axis=0)) / denom
    p1 = o1 + t1 * d1
    p2 = o2 + t2 * d2
    return (p1 + p2) / 2

# --- Plane Fitting ---
def fit_plane(points, init_z=None):
    centroid = np.mean(points, axis=0)
    _, _, vh = np.linalg.svd(points - centroid)
    normal = vh[-1]
    if init_z is not None and np.dot(init_z, normal) < 0:
        normal = -normal
    return centroid, normal

# --- Orientation Correction to Plane ---
def correct_orientation_to_plane(camera_poses, K, pair_results):
    all_points = []
    for i, pair in enumerate(pair_results):
        pts1, pts2 = pair['pts1'], pair['pts2']
        idx1, idx2 = i, i+1
        if len(pts1) == 0 or len(pts2) == 0:
            continue
        R1, t1 = camera_poses[idx1]['rotation_matrix'], camera_poses[idx1]['position_utm']
        R2, t2 = camera_poses[idx2]['rotation_matrix'], camera_poses[idx2]['position_utm']
        for pt1, pt2 in zip(pts1, pts2):
            ray1 = np.linalg.inv(K) @ np.array([pt1[0], pt1[1], 1.0])
            ray2 = np.linalg.inv(K) @ np.array([pt2[0], pt2[1], 1.0])
            ray1_world = R1.T @ ray1
            ray2_world = R2.T @ ray2
            o1 = t1
            o2 = t2
            p = closest_point_between_rays(o1, ray1_world, o2, ray2_world)
            all_points.append(p)
    all_points = np.array(all_points)
    if len(all_points) < 3:
        # Not enough points to fit a plane
        return [R['rotation_matrix'] for R in camera_poses]
    init_z = camera_poses[0]['rotation_matrix'][:,2]
    centroid, normal = fit_plane(all_points, init_z=init_z)
    # Compute average camera z-axis in world frame
    z_axes = [R['rotation_matrix'][:,2] for R in camera_poses]
    avg_z = np.mean(z_axes, axis=0)
    avg_z /= np.linalg.norm(avg_z)
    # Compute rotation to align avg_z with plane normal
    v = np.cross(avg_z, normal)
    c = np.dot(avg_z, normal)
    s = np.linalg.norm(v)
    if s < 1e-8:
        correction = np.eye(3)
    else:
        vx = np.array([[0, -v[2], v[1]],
                       [v[2], 0, -v[0]],
                       [-v[1], v[0], 0]])
        correction = np.eye(3) + vx + vx @ vx * ((1 - c) / (s**2))
    corrected_rots = [correction @ R['rotation_matrix'] for R in camera_poses]
    return corrected_rots

# --- DEM Lookup Stub ---
def dem_lookup(e, n):
    return 0.0  # Flat ground at z=0

# --- 3D Point Reconstruction from Correspondences ---
def reconstruct_3d_points(camera_poses, K, pair_results, R_correction=None):
    all_points = []
    for i, pair in enumerate(pair_results):
        pts1, pts2 = pair['pts1'], pair['pts2']
        idx1, idx2 = i, i+1
        if len(pts1) == 0 or len(pts2) == 0:
            continue
        R1, t1 = camera_poses[idx1]['rotation_matrix'], camera_poses[idx1]['position_utm']
        R2, t2 = camera_poses[idx2]['rotation_matrix'], camera_poses[idx2]['position_utm']
        if R_correction is not None:
            R1 = R_correction @ R1
            R2 = R_correction @ R2
        for pt1, pt2 in zip(pts1, pts2):
            ray1 = np.linalg.inv(K) @ np.array([pt1[0], pt1[1], 1.0])
            ray2 = np.linalg.inv(K) @ np.array([pt2[0], pt2[1], 1.0])
            ray1_world = R1.T @ ray1
            ray2_world = R2.T @ ray2
            o1 = t1
            o2 = t2
            p = closest_point_between_rays(o1, ray1_world, o2, ray2_world)
            all_points.append(p)
    return np.array(all_points)

# --- Global Orientation Correction using DEM ---
def optimize_orientation_to_dem(camera_poses, K, pair_results):
    # Only optimize pitch and roll (in degrees)
    def cost_fn(x):
        pitch, roll = x
        R_corr = R.from_euler('yx', [pitch, roll], degrees=True).as_matrix()
        points = reconstruct_3d_points(camera_poses, K, pair_results, R_correction=R_corr)
        if len(points) == 0:
            return 1e6
        e, n, z = points[:,0], points[:,1], points[:,2]
        z_dem = np.array([dem_lookup(ei, ni) for ei, ni in zip(e, n)])
        return np.mean((z - z_dem)**2)
    res = minimize(cost_fn, [0, 0], method='Powell')
    pitch_opt, roll_opt = res.x
    R_correction = R.from_euler('yx', [pitch_opt, roll_opt], degrees=True).as_matrix()
    return R_correction

# --- Estimate Relative Motion from Fundamental Matrix ---
def estimate_relative_motion_from_fundamental(pts1, pts2, K):
    # pts1, pts2: Nx2 arrays of corresponding points
    # K: 3x3 camera intrinsic matrix
    if len(pts1) < 8 or len(pts2) < 8:
        return np.eye(3), np.zeros(3)
    F, mask = cv2.findFundamentalMat(pts1, pts2, method=cv2.FM_RANSAC)
    if F is None or F.shape != (3,3):
        return np.eye(3), np.zeros(3)
    E = K.T @ F @ K
    # cv2.recoverPose expects points as Nx2 float32
    pts1f = np.asarray(pts1, dtype=np.float32)
    pts2f = np.asarray(pts2, dtype=np.float32)
    retval, R_est, t_est, mask_pose = cv2.recoverPose(E, pts1f, pts2f, K)
    return R_est, t_est.flatten()

# --- Main Pipeline ---

# Load .env
load_dotenv()

# Camera intrinsics
K = build_camera_matrix()
IMAGE_WIDTH_PX = int(os.getenv('IMAGE_WIDTH_PX'))
IMAGE_HEIGHT_PX = int(os.getenv('IMAGE_HEIGHT'))
DRIFT_WINDOW = int(os.getenv('DRIFT_WINDOW', 5))  # Default window size 5 if not set

# Get UTM start position and zone from the first camera pose
start_e, start_n, zone_number, zone_letter = (camera_poses[0]['position_utm'][0] + camera_poses[-1]['position_utm'][0])/2, (camera_poses[0]['position_utm'][1] + camera_poses[-1]['position_utm'][1])/2, camera_poses[0]['utm_zone'][0], camera_poses[0]['utm_zone'][1]
width_m, height_m, _ = camera_poses[-1]['position_utm']-camera_poses[0]['position_utm'] + 500
#spacing_m = 35  
utm_grid = generate_utm_grid(start_e, start_n, width_m, height_m, 500*int(os.getenv('NUM_CAPTURES')))

# Convert UTM grid to lat/lon for SRTM elevation query
#latlon_grid = utm_to_latlon(utm_grid, zone_number, zone_letter)

# Download DEM and get elevations
#min_lat, max_lat = latlon_grid[:,0].min(), latlon_grid[:,0].max()
#min_lon, max_lon = latlon_grid[:,1].min(), latlon_grid[:,1].max()
#dem_file = download_srtm((min_lon, min_lat, max_lon, max_lat))
#elevations = get_elevations(latlon_grid, dem_file)
elevations = np.random.rand(utm_grid.shape[0])*10

# Combine UTM grid and elevations
utm_with_alt = np.hstack([utm_grid, elevations[:, None]])

# Projection
visible_list = project_and_filter_visible(utm_with_alt, camera_poses, K, IMAGE_WIDTH_PX, IMAGE_HEIGHT_PX)

# Correspondence and fundamental matrix estimation
pair_results = process_all_pairs(visible_list)

# Build relative rotation chain using fundamental matrix/essential matrix
R_seq = []
R_current = camera_poses[0]['rotation_matrix']
R_seq.append(R_current)
for i, pair in enumerate(pair_results):
    pts1, pts2 = pair['pts1'], pair['pts2']
    R_rel, t_rel = estimate_relative_motion_from_fundamental(pts1, pts2, K)
    R_current = R_rel @ R_current
    R_seq.append(R_current)

# For visualization, use mean terrain elevation as the plane
plane_z = np.mean(utm_with_alt[:,2])
corners_px = get_image_corners(IMAGE_WIDTH_PX, IMAGE_HEIGHT_PX)

# True footprints
true_footprints = []
true_positions = []
for pose in camera_poses:
    Rmat = pose['rotation_matrix']
    t = pose['position_utm']
    fp = cast_corners_to_plane(K, Rmat, t, corners_px, plane_z)
    true_footprints.append(fp)
    true_positions.append(t[:2])  # UTM Easting, Northing
true_positions = np.array(true_positions)

# Reconstructed footprints (using fundamental/essential matrix chain)
recon_footprints = []
recon_positions = []
for i, Rmat in enumerate(R_seq):
    t = camera_poses[i]['position_utm']
    fp = cast_corners_to_plane(K, Rmat, t, corners_px, plane_z)
    recon_footprints.append(fp)
    recon_positions.append(t[:2])
recon_positions = np.array(recon_positions)

# --- DC Removal for Euler Angles ---
def remove_dc_from_euler_angles(eulers, window):
    # eulers: Nx3 array (unwrapped, in degrees)
    n = eulers.shape[0]
    eulers_dc = np.zeros_like(eulers)
    for i in range(n):
        start = max(0, i - window)
        end = min(n, i + window + 1)
        mean_dc = np.mean(eulers[start:end], axis=0) - [-180,0,90]
        eulers_dc[i] = eulers[i] - mean_dc 
    return eulers_dc

# Visualization with keypoints

def plot_footprints_with_keypoints(true_positions, true_footprints, recon_positions, recon_footprints, utm_grid):
    plt.figure(figsize=(16, 9))
    # Plot terrain keypoints
    plt.scatter(utm_grid[:,0], utm_grid[:,1], s=1, c='gray', alpha=0.3, label='Terrain keypoints')
    # True footprints and cameras
    for fp in true_footprints:
        plt.plot(fp[:,0], fp[:,1], 'g-', label='True footprint' if 'True footprint' not in plt.gca().get_legend_handles_labels()[1] else "")
    plt.plot(true_positions[:,0], true_positions[:,1], 'go', label='True camera')
    # Reconstructed footprints and cameras
    for fp in recon_footprints:
        plt.plot(fp[:,0], fp[:,1], 'r--', label='Reconstructed footprint' if 'Reconstructed footprint' not in plt.gca().get_legend_handles_labels()[1] else "")
    plt.plot(recon_positions[:,0], recon_positions[:,1], 'ro', label='Reconstructed camera')
    plt.xlabel('UTM Easting (m)')
    plt.ylabel('UTM Northing (m)')
    plt.legend()
    plt.title('Camera Positions, Image Footprints, and Terrain Keypoints (UTM)')
    plt.axis('equal')
    plt.show()

# Plot spatial footprints and keypoints
plot_footprints_with_keypoints(true_positions, [fp[:,:2] for fp in true_footprints], recon_positions, [fp[:,:2] for fp in recon_footprints], utm_grid)

# --- Plot Euler Angles for Each Pose ---
def plot_euler_angles(true_rots, recon_rots):
    # true_rots, recon_rots: list of 3x3 rotation matrices
    true_eulers = np.array([R.from_matrix(Rmat).as_euler('xyz', degrees=True) for Rmat in true_rots])
    recon_eulers = np.array([R.from_matrix(Rmat).as_euler('xyz', degrees=True) for Rmat in recon_rots])
    # Unwrap roll (index 0) in radians, then convert back to degrees
    true_eulers_unwrap = true_eulers.copy()
    recon_eulers_unwrap = recon_eulers.copy()
    for arr in [true_eulers_unwrap, recon_eulers_unwrap]:
        arr[:,0] = np.unwrap(np.deg2rad(arr[:,0])) * 180/np.pi
    fig, axs = plt.subplots(3, 1, figsize=(12, 8), sharex=True)
    labels = ['Roll (deg)', 'Pitch (deg)', 'Yaw (deg)']
    for i in range(3):
        axs[i].plot(true_eulers_unwrap[:,i], 'g-', label='True')
        axs[i].plot(recon_eulers_unwrap[:,i], 'r--', label='Reconstructed')
        axs[i].set_ylabel(labels[i])
        axs[i].legend()
    axs[2].set_xlabel('Pose index')
    plt.suptitle('Euler Angles (XYZ) for Each Pose (Roll Unwrapped)')
    plt.show()

# Plot Euler angles for all poses
true_rots = [pose['rotation_matrix'] for pose in camera_poses]
recon_rots = R_seq  # or rots_opt if using optimized orientations

# Compute Euler angles and unwrap
true_eulers = np.array([R.from_matrix(Rmat).as_euler('xyz', degrees=True) for Rmat in true_rots])
recon_eulers = np.array([R.from_matrix(Rmat).as_euler('xyz', degrees=True) for Rmat in recon_rots])
for arr in [true_eulers, recon_eulers]:
    for j in range(3):
        arr[:,j] = np.unwrap(np.deg2rad(arr[:,j])) * 180/np.pi

# Remove DC (mean) in a sliding window
DRIFT_WINDOW = int(os.getenv('DRIFT_WINDOW', 5))
recon_eulers_dc = remove_dc_from_euler_angles(recon_eulers, DRIFT_WINDOW)

# Convert DC-corrected Euler angles back to rotation matrices
recon_rots_dc = [R.from_euler('xyz', euler, degrees=True).as_matrix() for euler in recon_eulers_dc]

# Reconstruct DC-corrected footprints
recon_footprints_dc = []
recon_positions_dc = []
for i, Rmat in enumerate(recon_rots_dc):
    t = camera_poses[i]['position_utm']
    fp = cast_corners_to_plane(K, Rmat, t, corners_px, plane_z)
    recon_footprints_dc.append(fp)
    recon_positions_dc.append(t[:2])
recon_positions_dc = np.array(recon_positions_dc)

# Plot spatial footprints and keypoints (add DC-corrected footprints)
def plot_footprints_with_keypoints_and_dc(true_positions, true_footprints, recon_positions, recon_footprints, recon_positions_dc, recon_footprints_dc, utm_grid):
    plt.figure(figsize=(16, 9))
    plt.scatter(utm_grid[:,0], utm_grid[:,1], s=1, c='gray', alpha=0.3, label='Terrain keypoints')
    for fp in true_footprints:
        plt.plot(fp[:,0], fp[:,1], 'g-', label='True footprint' if 'True footprint' not in plt.gca().get_legend_handles_labels()[1] else "")
    plt.plot(true_positions[:,0], true_positions[:,1], 'go', label='True camera')
    for fp in recon_footprints:
        plt.plot(fp[:,0], fp[:,1], 'r--', label='Reconstructed footprint' if 'Reconstructed footprint' not in plt.gca().get_legend_handles_labels()[1] else "")
    plt.plot(recon_positions[:,0], recon_positions[:,1], 'ro', label='Reconstructed camera')
    for fp in recon_footprints_dc:
        plt.plot(fp[:,0], fp[:,1], 'b-.', label='Reconstructed (DC removed)' if 'Reconstructed (DC removed)' not in plt.gca().get_legend_handles_labels()[1] else "")
    plt.plot(recon_positions_dc[:,0], recon_positions_dc[:,1], 'bo', label='Reconstructed camera (DC removed)')
    plt.xlabel('UTM Easting (m)')
    plt.ylabel('UTM Northing (m)')
    plt.legend()
    plt.title('Camera Positions, Image Footprints, and Terrain Keypoints (UTM)')
    plt.axis('equal')
    plt.show()

plot_footprints_with_keypoints_and_dc(true_positions, [fp[:,:2] for fp in true_footprints], recon_positions, [fp[:,:2] for fp in recon_footprints], recon_positions_dc, [fp[:,:2] for fp in recon_footprints_dc], utm_grid)

# Plot Euler angles for all poses (true, estimated, DC-corrected)
def plot_euler_angles(true_eulers, recon_eulers, recon_eulers_dc):
    fig, axs = plt.subplots(3, 1, figsize=(12, 8), sharex=True)
    labels = ['Roll (deg)', 'Pitch (deg)', 'Yaw (deg)']
    for i in range(3):
        axs[i].plot(true_eulers[:,i], 'g-', label='True')
        axs[i].plot(recon_eulers[:,i], 'r--', label='Reconstructed')
        axs[i].plot(recon_eulers_dc[:,i], 'b-.', label='Reconstructed (DC removed)')
        axs[i].set_ylabel(labels[i])
        axs[i].legend()
    axs[2].set_xlabel('Pose index')
    plt.suptitle('Euler Angles (XYZ) for Each Pose (Roll Unwrapped, DC Removed)')
    plt.show()

plot_euler_angles(true_eulers, recon_eulers, recon_eulers_dc) 