import torch
import numpy as np
import matplotlib.pyplot as plt
from shapely.geometry import Polygon
from shapely.ops import unary_union
from generate_test_poses import generate_test_poses, generate_nominal_poses
from generate_correspondences import generate_ground_correspondences, generate_image_correspondences
from solver import CameraPoseOptimiser, axis_angle_to_matrix, get_intrinsics, project_point

# Parameters
NUM_GROUND = 2
NUM_IMAGE_PER_PAIR = 100
POSE_NOISE_STD = 2.0  # meters for position, radians for rotation
FOOTPRINT_COLOR_TRUE = 'b'
FOOTPRINT_COLOR_REC = 'g'

# 1. Generate true poses
true_poses = generate_test_poses()  # [N, 6]
N = true_poses.shape[0]

# 2. Generate correspondences
ground_corrs = generate_ground_correspondences(true_poses, num=NUM_GROUND)
img_corrs = generate_image_correspondences(true_poses, num_per_pair=NUM_IMAGE_PER_PAIR,noise_std=5)

# Debug printouts for correspondence counts
print(f"[DEBUG] Number of ground correspondences: {len(ground_corrs)}")
print(f"[DEBUG] Number of image correspondences: {len(img_corrs)}")
if len(ground_corrs) == 0:
    print("[WARNING] No ground correspondences generated!")
if len(img_corrs) == 0:
    print("[WARNING] No image correspondences generated!")

# 3. Generate nominal poses as initial guesses (without roll/pitch/yaw noise)
init_poses = generate_nominal_poses()

# Add Gaussian noise to nominal positions (5m standard deviation in each dimension)
position_noise = torch.randn_like(init_poses[:, :3]) * 5.0  # 5m std dev
init_poses[:, :3] += position_noise

# 4. Run optimiser
optimiser = CameraPoseOptimiser(
    init_poses=init_poses,
    ground_corrs=ground_corrs,
    img_corrs=img_corrs,
    optimiser_type='lbfgs',
    lr=1e-3,
    pose_position_weight=0,
    pose_orientation_weight=0,
    ground_corr_weight=1e-6 ,
    img_corr_weight=10.0,
    max_iters=16000
)
recovered_poses, final_loss = optimiser.optimise()

# 6. Evaluate loss at true poses for comparison
print("\n" + "="*60)
print("LOSS EVALUATION AT TRUE POSES")
print("="*60)

# Create a temporary optimiser with true poses to evaluate loss
true_poses_tensor = true_poses.to(optimiser.device)
temp_optimiser = CameraPoseOptimiser(
    init_poses=init_poses,  
    ground_corrs=ground_corrs,
    img_corrs=img_corrs,
    optimiser_type='adam',
    lr=0.0,
    pose_position_weight=0,
    pose_orientation_weight=0,
    ground_corr_weight=1e-6,
    img_corr_weight=10.0,
    max_iters=1,  # Not actually running optimization
    device=optimiser.device
)

# Replace the parameter with true poses and evaluate loss
temp_optimiser.poses.data = true_poses_tensor
true_total, true_pos, true_ori, true_ground, true_img, true_cv = temp_optimiser.loss()

print(f"Loss at TRUE poses:")
print(f"  Total: {float(true_total):.6f}")
print(f"  Position prior: {float(true_pos):.6f}")
print(f"  Orientation prior: {float(true_ori):.6f}")
print(f"  Ground correspondence: {float(true_ground):.6f}")
print(f"  Image coplanarity: {float(true_img):.6f}")
print(f"  Constant velocity: {float(true_cv):.6f}")

print(f"\nLoss at RECOVERED poses:")
print(f"  Total: {float(final_loss[0]):.6f}")
print(f"  Position prior: {float(final_loss[1]):.6f}")
print(f"  Orientation prior: {float(final_loss[2]):.6f}")
print(f"  Ground correspondence: {float(final_loss[3]):.6f}")
print(f"  Image coplanarity: {float(final_loss[4]):.6f}")
print(f"  Constant velocity: {float(final_loss[5]):.6f}")

print(f"\nLoss difference (recovered - true):")
print(f"  Total: {float(final_loss[0] - true_total):.6f}")
print(f"  Position prior: {float(final_loss[1] - true_pos):.6f}")
print(f"  Orientation prior: {float(final_loss[2] - true_ori):.6f}")
print(f"  Ground correspondence: {float(final_loss[3] - true_ground):.6f}")
print(f"  Image coplanarity: {float(final_loss[4] - true_img):.6f}")
print(f"  Constant velocity: {float(final_loss[5] - true_cv):.6f}")

# Check if true poses actually give lower loss
if true_total < final_loss[0]:
    print(f"\n✓ TRUE poses give LOWER loss than recovered poses")
    print(f"  This suggests an OPTIMIZATION problem (gradient descent didn't find global minimum)")
else:
    print(f"\n✗ TRUE poses give HIGHER loss than recovered poses")
    print(f"  This suggests a LOSS MODELING problem (true poses don't minimize the loss)")

print("="*60)

def compute_camera_footprint_polygon(poses, camera_idx, fx, fy, cx, cy, image_width, image_height):
    """Compute the footprint polygon for a single camera"""
    pos = poses[camera_idx, :3].cpu().numpy()
    rot = axis_angle_to_matrix(poses[camera_idx, 3:6].unsqueeze(0))[0].cpu().numpy()
    
    # Image corners in pixel coordinates
    corners = np.array([
        [0, 0],
        [image_width, 0],
        [image_width, image_height],
        [0, image_height]
    ])
    
    ground_pts = []
    for u, v in corners:
        ray_cam = np.array([(u - cx) / fx, (v - cy) / fy, 1.0])
        ray_cam = ray_cam / np.linalg.norm(ray_cam)
        ray_world = rot.T @ ray_cam
        if abs(ray_world[2]) < 1e-6:
            continue
        t = (0 - pos[2]) / ray_world[2]
        if t < 0:
            continue
        pt3d = pos + t * ray_world
        ground_pts.append(pt3d[:2])
    
    if len(ground_pts) >= 3:
        return Polygon(ground_pts)
    else:
        return None

def compute_total_footprint(poses, fx, fy, cx, cy, image_width, image_height):
    """Compute the union of all camera footprints"""
    footprints = []
    for i in range(poses.shape[0]):
        footprint = compute_camera_footprint_polygon(poses, i, fx, fy, cx, cy, image_width, image_height)
        if footprint is not None:
            footprints.append(footprint)
    
    if footprints:
        return unary_union(footprints)
    else:
        return None

def calculate_iou(poly1, poly2):
    """Calculate intersection over union between two polygons"""
    if poly1 is None or poly2 is None:
        return 0.0
    
    try:
        intersection = poly1.intersection(poly2)
        union = poly1.union(poly2)
        
        if union.area == 0:
            return 0.0
        
        return intersection.area / union.area
    except:
        return 0.0

# 7. Footprint Analysis
print("\n" + "="*60)
print("FOOTPRINT ANALYSIS")
print("="*60)

# Calculate total footprints
fx, fy, cx, cy = get_intrinsics()
IMAGE_WIDTH = int(cx * 2)  # crude, but cx is principal point
IMAGE_HEIGHT = int(cy * 2)

true_total_footprint = compute_total_footprint(true_poses, fx, fy, cx, cy, IMAGE_WIDTH, IMAGE_HEIGHT)
recovered_total_footprint = compute_total_footprint(recovered_poses, fx, fy, cx, cy, IMAGE_WIDTH, IMAGE_HEIGHT)
nominal_total_footprint = compute_total_footprint(init_poses, fx, fy, cx, cy, IMAGE_WIDTH, IMAGE_HEIGHT)

# Calculate areas
true_area = true_total_footprint.area if true_total_footprint else 0.0
recovered_area = recovered_total_footprint.area if recovered_total_footprint else 0.0
nominal_area = nominal_total_footprint.area if nominal_total_footprint else 0.0

print(f"True poses total footprint area: {true_area:.2f} m²")
print(f"Nominal poses total footprint area: {nominal_area:.2f} m²")
print(f"Recovered poses total footprint area: {recovered_area:.2f} m²")
print(f"Area difference (nominal - true): {nominal_area - true_area:.2f} m²")
print(f"Area difference (recovered - true): {recovered_area - true_area:.2f} m²")

# Calculate percentage differences
if true_area > 0:
    nominal_percent_diff = ((nominal_area - true_area) / true_area) * 100
    recovered_percent_diff = ((recovered_area - true_area) / true_area) * 100
    
    print(f"Area percentage difference (nominal vs true): {nominal_percent_diff:+.2f}%")
    print(f"Area percentage difference (recovered vs true): {recovered_percent_diff:+.2f}%")
else:
    print("Cannot calculate percentage differences (true area is zero)")

# Calculate IoU between true and recovered
iou_true_recovered = calculate_iou(true_total_footprint, recovered_total_footprint)
print(f"Intersection over Union (true vs recovered): {iou_true_recovered:.4f}")

# Calculate IoU between true and nominal
iou_true_nominal = calculate_iou(true_total_footprint, nominal_total_footprint)
print(f"Intersection over Union (true vs nominal): {iou_true_nominal:.4f}")

# Assess improvement
if iou_true_recovered > iou_true_nominal:
    improvement = iou_true_recovered - iou_true_nominal
    print(f"✓ Optimization improved IoU by: {improvement:.4f}")
else:
    degradation = iou_true_nominal - iou_true_recovered
    print(f"✗ Optimization degraded IoU by: {degradation:.4f}")

# Overall assessment
if iou_true_recovered > 0.9:
    print("✓ Excellent overlap (IoU > 0.9)")
elif iou_true_recovered > 0.7:
    print("✓ Good overlap (IoU > 0.7)")
elif iou_true_recovered > 0.5:
    print("~ Moderate overlap (IoU > 0.5)")
else:
    print("✗ Poor overlap (IoU ≤ 0.5)")

print("="*60)

# 8. Position Error Analysis
print("\n" + "="*60)
print("POSITION ERROR ANALYSIS")
print("="*60)

# Calculate position errors (distances between footprint corner positions)
def calculate_footprint_corner_errors(poses1, poses2, fx, fy, cx, cy, image_width, image_height):
    """Calculate distances between corresponding footprint corner positions"""
    all_errors = []
    
    for i in range(poses1.shape[0]):
        # Get footprint corners for both pose sets
        corners1 = compute_camera_footprint_polygon(poses1, i, fx, fy, cx, cy, image_width, image_height)
        corners2 = compute_camera_footprint_polygon(poses2, i, fx, fy, cx, cy, image_width, image_height)
        
        if corners1 is not None and corners2 is not None:
            # Get corner coordinates
            coords1 = np.array(corners1.exterior.coords)[:-1]  # Remove duplicate last point
            coords2 = np.array(corners2.exterior.coords)[:-1]  # Remove duplicate last point
            
            # Calculate distances between corresponding corners
            if len(coords1) == len(coords2) and len(coords1) >= 3:
                distances = np.linalg.norm(coords1 - coords2, axis=1)
                all_errors.extend(distances)
    
    return np.array(all_errors)

# Calculate errors
nominal_errors = calculate_footprint_corner_errors(true_poses, init_poses, fx, fy, cx, cy, IMAGE_WIDTH, IMAGE_HEIGHT)
recovered_errors = calculate_footprint_corner_errors(true_poses, recovered_poses, fx, fy, cx, cy, IMAGE_WIDTH, IMAGE_HEIGHT)

# Statistics for nominal vs true
nominal_median = np.median(nominal_errors)
nominal_mean = np.mean(nominal_errors)
nominal_max = np.max(nominal_errors)

# Statistics for recovered vs true
recovered_median = np.median(recovered_errors)
recovered_mean = np.mean(recovered_errors)
recovered_max = np.max(recovered_errors)

print("Footprint corner position errors (nominal vs true):")
print(f"  Median: {nominal_median:.3f} m")
print(f"  Mean:   {nominal_mean:.3f} m")
print(f"  Max:    {nominal_max:.3f} m")

print("\nFootprint corner position errors (recovered vs true):")
print(f"  Median: {recovered_median:.3f} m")
print(f"  Mean:   {recovered_mean:.3f} m")
print(f"  Max:    {recovered_max:.3f} m")

# Assess improvement
median_improvement = nominal_median - recovered_median
mean_improvement = nominal_mean - recovered_mean
max_improvement = nominal_max - recovered_max

print(f"\nImprovement (nominal - recovered):")
print(f"  Median: {median_improvement:.3f} m")
print(f"  Mean:   {mean_improvement:.3f} m")
print(f"  Max:    {max_improvement:.3f} m")

if median_improvement > 0:
    print(f"✓ Optimization improved median corner position accuracy by {median_improvement:.3f} m")
else:
    print(f"✗ Optimization degraded median corner position accuracy by {abs(median_improvement):.3f} m")

print("="*60)

# 5. Visualisation
fx, fy, cx, cy = get_intrinsics()
IMAGE_WIDTH = int(cx * 2)  # crude, but cx is principal point
IMAGE_HEIGHT = int(cy * 2)

fig, ax = plt.subplots(figsize=(18, 10))

# Plot true and recovered camera positions and footprints first, then initial last for visibility

def plot_positions(poses, color, label, marker='o', zorder=1):
    xs = poses[:, 0].cpu().numpy()
    ys = poses[:, 1].cpu().numpy()
    ax.scatter(xs, ys, c=color, label=label, s=60, marker=marker, edgecolors='k', zorder=zorder)

def plot_footprints(poses, color, label, linestyle='-', linewidth=1.5, alpha=0.5, zorder=1):
    for i in range(poses.shape[0]):
        pos = poses[i, :3].cpu().numpy()
        rot = axis_angle_to_matrix(poses[i, 3:6].unsqueeze(0))[0].cpu().numpy()
        corners = np.array([
            [0, 0],
            [IMAGE_WIDTH, 0],
            [IMAGE_WIDTH, IMAGE_HEIGHT],
            [0, IMAGE_HEIGHT]
        ])
        ground_pts = []
        for u, v in corners:
            ray_cam = np.array([(u - cx) / fx, (v - cy) / fy, 1.0])
            ray_cam = ray_cam / np.linalg.norm(ray_cam)
            ray_world = rot.T @ ray_cam
            if abs(ray_world[2]) < 1e-6:
                continue
            t = (0 - pos[2]) / ray_world[2]
            if t < 0:
                continue
            pt3d = pos + t * ray_world
            ground_pts.append(pt3d[:2])
        if len(ground_pts) == 4:
            ground_pts = np.array(ground_pts)
            ax.plot(
                np.append(ground_pts[:, 0], ground_pts[0, 0]),
                np.append(ground_pts[:, 1], ground_pts[0, 1]),
                color=color, linestyle=linestyle, alpha=alpha, linewidth=linewidth, label=label if i == 0 else None, zorder=zorder
            )

# 1. Plot true and recovered footprints/positions (alpha=0.5, thinner lines, lower zorder)
plot_footprints(true_poses, 'blue', 'True Camera Footprint', linestyle='-', linewidth=1.5, alpha=0.5, zorder=1)
plot_footprints(recovered_poses, 'green', 'Recovered Camera Footprint', linestyle='-', linewidth=1.5, alpha=0.5, zorder=2)
plot_positions(true_poses, 'blue', 'True Camera Positions', marker='o', zorder=3)
plot_positions(recovered_poses, 'green', 'Recovered Camera Positions', marker='o', zorder=4)

# 2. Plot initial footprints/positions last (alpha=1.0, thick dashed orange, higher zorder)
plot_footprints(init_poses, '#FF8800', 'Initial Camera Footprint', linestyle='--', linewidth=3, alpha=1.0, zorder=10)
plot_positions(init_poses, '#FF8800', 'Initial Camera Positions', marker='s', zorder=11)

# Plot ground correspondences (red dots)
ground_points = np.array([c['world_point'] for c in ground_corrs])
ax.scatter(ground_points[:, 0], ground_points[:, 1], c='red', label='Ground Correspondences', s=30, marker='x')

# Plot image correspondences (gray dots at their 3D locations)
# For each, plot the 3D point used to generate the correspondence (from image_index1, pixel1)
img_corr_points = []
for c in img_corrs:
    idx = c['image_index1']
    u, v = c['pixel1']
    pos = true_poses[idx, :3].cpu().numpy()
    rot = axis_angle_to_matrix(true_poses[idx, 3:6].unsqueeze(0))[0].cpu().numpy()
    ray_cam = np.array([(u - cx) / fx, (v - cy) / fy, 1.0])
    ray_cam = ray_cam / np.linalg.norm(ray_cam)
    ray_world = rot.T @ ray_cam
    # Find intersection with plane z=0
    if abs(ray_world[2]) < 1e-6:
        continue
    t = (0 - pos[2]) / ray_world[2]
    if t < 0:
        continue
    pt3d = pos + t * ray_world
    img_corr_points.append(pt3d)
if img_corr_points:
    img_corr_points = np.array(img_corr_points)
    ax.scatter(img_corr_points[:, 0], img_corr_points[:, 1], c='gray', label='Image Correspondences', s=10, alpha=0.5)

ax.set_xlabel('Easting (m)')
ax.set_ylabel('Northing (m)')
ax.set_title('Camera Pose Optimisation: Top-Down View')
ax.legend()
ax.axis('equal')
plt.tight_layout()
plt.show() 