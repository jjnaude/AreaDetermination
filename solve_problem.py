import torch
import numpy as np
import json
import matplotlib.pyplot as plt
import os
import time
from shapely.geometry import Polygon
from shapely.ops import unary_union
from solver import CameraPoseOptimiser, axis_angle_to_matrix, get_intrinsics, project_point
from problem_format import load_problem, save_problem, save_problem_with_both_formats

def backproject_pixel_to_height_plane(pixel, pose, target_height, fx, fy, cx, cy):
    """
    Backproject a pixel to a 3D point on a horizontal plane at a specific height.
    
    Args:
        pixel: [u, v] pixel coordinates
        pose: [x, y, z, rx, ry, rz] camera pose (axis-angle)
        target_height: z-coordinate of the horizontal plane
        fx, fy, cx, cy: Camera intrinsics
    
    Returns:
        [x, y, z] 3D point where the pixel ray intersects the plane at target_height
        Returns None if ray doesn't intersect (parallel to plane or pointing away)
    """
    # Extract camera position and rotation
    cam_position = pose[:3].cpu().numpy() if torch.is_tensor(pose) else np.array(pose[:3])
    
    if torch.is_tensor(pose):
        R_cam_to_world = axis_angle_to_matrix(pose[3:6].unsqueeze(0))[0].cpu().numpy()
    else:
        R_cam_to_world = axis_angle_to_matrix(torch.tensor(pose[3:6]).unsqueeze(0))[0].cpu().numpy()
    
    # Convert pixel to ray in camera coordinates
    u, v = pixel
    ray_cam = np.array([(u - cx) / fx, (v - cy) / fy, 1.0])
    ray_cam = ray_cam / np.linalg.norm(ray_cam)
    
    # Transform ray direction from camera to world coordinates
    # R_cam_to_world @ vec_cam gives vec_world
    ray_world = R_cam_to_world @ ray_cam
    
    # Intersect ray with horizontal plane at target_height
    # Ray: P = cam_position + t * ray_world
    # Plane: z = target_height
    # Solve: cam_position[2] + t * ray_world[2] = target_height
    
    if abs(ray_world[2]) < 1e-6:
        # Ray is parallel to plane
        return None
    
    t = (target_height - cam_position[2]) / ray_world[2]
    
    if t < 0:
        # Intersection is behind camera
        return None
    
    # Compute 3D intersection point
    point_3d = cam_position + t * ray_world
    
    return point_3d.tolist()

def axis_angle_to_forward_up(poses_tensor):
    """
    Convert axis-angle poses to forward/up vector format.
    
    Args:
        poses_tensor: Tensor of shape [N, 6] with [x, y, z, rx, ry, rz]
    
    Returns:
        List of pose objects with position and orientation fields
    """
    poses_list = []
    
    for i in range(poses_tensor.shape[0]):
        # Extract position and orientation
        position = poses_tensor[i, :3].cpu().numpy().tolist()
        axis_angle = poses_tensor[i, 3:6].cpu().numpy()
        
        # Convert axis-angle to rotation matrix
        rot_matrix = axis_angle_to_matrix(torch.tensor(axis_angle).unsqueeze(0))[0].cpu().numpy()
        
        # Extract camera coordinate axes from rotation matrix
        # R = [right, up, forward] where each is a column vector
        right = rot_matrix[:, 0]   # X-axis (right)
        up = rot_matrix[:, 1]      # Y-axis (up)
        forward = rot_matrix[:, 2] # Z-axis (forward)
        
        # Camera convention: forward points in the direction the camera is looking
        # In camera coordinates, this is typically the negative Z direction
        # So we need to flip the forward vector to match the convention
        #forward = -forward
        
        pose_obj = {
            "position": position,
            "orientation": {
                "forward": forward.tolist(),
                "up": up.tolist()
            }
        }
        poses_list.append(pose_obj)
    
    return poses_list

def forward_up_to_axis_angle(poses_list):
    """
    Convert forward/up vector poses to axis-angle format.
    
    Args:
        poses_list: List of pose objects with position and orientation fields
    
    Returns:
        Tensor of shape [N, 6] with [x, y, z, rx, ry, rz]
    """
    poses_tensor_list = []
    
    for pose_obj in poses_list:
        # Extract position
        position = np.array(pose_obj["position"])
        
        # Extract orientation vectors
        forward = np.array(pose_obj["orientation"]["forward"])
        up = np.array(pose_obj["orientation"]["up"])
        
        # Ensure vectors are unit vectors
        forward = forward / np.linalg.norm(forward)
        up = up / np.linalg.norm(up)
        
        # Camera convention: forward points in the direction the camera is looking
        # In camera coordinates, this is typically the negative Z direction
        # So we need to flip the forward vector back to camera coordinate system
        forward = -forward
        
        # Compute right vector (forward × up)
        right = np.cross(forward, up)
        right = right / np.linalg.norm(right)
        
        # Recompute up to ensure orthogonality and right-handed coordinate system
        up = np.cross(right, forward)
        
        # Ensure we have a right-handed coordinate system
        # If determinant is negative, flip one vector
        test_matrix = np.column_stack([right, up, forward])
        if np.linalg.det(test_matrix) < 0:
            # Flip the up vector to maintain right-handedness
            up = -up
        
        # Build rotation matrix [right, up, forward]
        rot_matrix = np.column_stack([right, up, forward])
        
        # Debug: Check determinant
        det = np.linalg.det(rot_matrix)
        if det < 0:
            # Flip one vector to make it right-handed
            forward = -forward
            rot_matrix = np.column_stack([right, up, forward])
        
        # Convert to axis-angle using Rodrigues' formula
        try:
            from scipy.spatial.transform import Rotation
            r = Rotation.from_matrix(rot_matrix)
            axis_angle = r.as_rotvec()
        except ImportError:
            # Fallback implementation if scipy is not available
            trace = np.trace(rot_matrix)
            if abs(trace - 3) < 1e-6:
                # Identity matrix - no rotation
                axis_angle = np.zeros(3)
            else:
                angle = np.arccos(np.clip((trace - 1) / 2, -1, 1))
                axis = np.array([
                    rot_matrix[2, 1] - rot_matrix[1, 2],
                    rot_matrix[0, 2] - rot_matrix[2, 0],
                    rot_matrix[1, 0] - rot_matrix[0, 1]
                ]) / (2 * np.sin(angle))
                axis_angle = angle * axis
        
        # Combine position and orientation
        pose_tensor = np.concatenate([position, axis_angle])
        poses_tensor_list.append(pose_tensor)
    
    return torch.tensor(np.array(poses_tensor_list), dtype=torch.float32)

def compute_epipolar_line_error(pixel1, pixel2, pose1, pose2, fx, fy, cx, cy):
    """
    Compute the closest points on epipolar lines for both images.
    
    For a correspondence, pixel2 should lie on the epipolar line in image 2 defined by pixel1,
    and pixel1 should lie on the epipolar line in image 1 defined by pixel2.
    
    Args:
        pixel1: [u, v] pixel in image 1
        pixel2: [u, v] pixel in image 2
        pose1: Camera pose 1 [x, y, z, rx, ry, rz]
        pose2: Camera pose 2 [x, y, z, rx, ry, rz]
        fx, fy, cx, cy: Camera intrinsics
    
    Returns:
        Tuple of (closest_epi1, closest_epi2)
        - closest_epi1: [u, v] closest point on epipolar line in image 1 to pixel1
        - closest_epi2: [u, v] closest point on epipolar line in image 2 to pixel2
    """
    # Extract positions and rotations
    pos1 = pose1[:3].cpu().numpy() if torch.is_tensor(pose1) else np.array(pose1[:3])
    pos2 = pose2[:3].cpu().numpy() if torch.is_tensor(pose2) else np.array(pose2[:3])
    
    if torch.is_tensor(pose1):
        R1_cam_to_world = axis_angle_to_matrix(pose1[3:6].unsqueeze(0))[0].cpu().numpy()
    else:
        R1_cam_to_world = axis_angle_to_matrix(torch.tensor(pose1[3:6]).unsqueeze(0))[0].cpu().numpy()
    
    if torch.is_tensor(pose2):
        R2_cam_to_world = axis_angle_to_matrix(pose2[3:6].unsqueeze(0))[0].cpu().numpy()
    else:
        R2_cam_to_world = axis_angle_to_matrix(torch.tensor(pose2[3:6]).unsqueeze(0))[0].cpu().numpy()
    
    # Create camera intrinsic matrix K
    K = np.array([
        [fx, 0, cx],
        [0, fy, cy],
        [0, 0, 1]
    ])
    K_inv = np.linalg.inv(K)
    
    # Compute Essential matrix: E = [t]_x * R
    # where R is rotation from camera 1 to camera 2, t is translation from 1 to 2
    R_1_to_2 = R2_cam_to_world.T @ R1_cam_to_world  # R_world_to_cam2 @ R_cam1_to_world
    t_1_to_2 = R2_cam_to_world.T @ (pos2 - pos1)  # Translation in camera 2 coordinates
    
    # Skew-symmetric matrix for cross product
    t_x = np.array([
        [0, -t_1_to_2[2], t_1_to_2[1]],
        [t_1_to_2[2], 0, -t_1_to_2[0]],
        [-t_1_to_2[1], t_1_to_2[0], 0]
    ])
    
    E = t_x @ R_1_to_2
    
    # Fundamental matrix: F = K^-T * E * K^-1
    F = K_inv.T @ E @ K_inv
    
    # Convert pixels to homogeneous coordinates
    p1 = np.array([pixel1[0], pixel1[1], 1.0])
    p2 = np.array([pixel2[0], pixel2[1], 1.0])
    
    # Compute epipolar line in image 2: l2 = F @ p1
    # Line equation: l2[0]*u + l2[1]*v + l2[2] = 0
    epipolar_line_2 = F @ p1
    a2, b2, c2 = epipolar_line_2
    
    # Find closest point on epipolar line in image 2 to pixel2
    t2 = (a2 * p2[0] + b2 * p2[1] + c2) / (a2**2 + b2**2)
    closest_point_2 = np.array([p2[0] - t2 * a2, p2[1] - t2 * b2])
    
    # Compute epipolar line in image 1: l1 = F^T @ p2
    # (fundamental matrix is used in transpose for the other direction)
    epipolar_line_1 = F.T @ p2
    a1, b1, c1 = epipolar_line_1
    
    # Find closest point on epipolar line in image 1 to pixel1
    t1 = (a1 * p1[0] + b1 * p1[1] + c1) / (a1**2 + b1**2)
    closest_point_1 = np.array([p1[0] - t1 * a1, p1[1] - t1 * b1])
    
    return closest_point_1.tolist(), closest_point_2.tolist()

def augment_ground_correspondences_with_projections(ground_corrs, poses, fx, fy, cx, cy):
    """
    Augment ground correspondences with projected_pixel, backprojected_point, 
    and height_agnostic_backprojected_point fields.
    
    Args:
        ground_corrs: List of ground correspondence dictionaries
        poses: Camera poses tensor [N, 6]
        fx, fy, cx, cy: Camera intrinsics
    
    Returns:
        List of augmented ground correspondences
    """
    augmented_corrs = []
    
    for corr in ground_corrs:
        # Create a copy to avoid modifying the original
        augmented_corr = corr.copy()
        
        cam_idx = corr['image_index']
        world_pt = torch.tensor(corr['world_point'], dtype=poses.dtype, device=poses.device).unsqueeze(0)
        pixel = corr['pixel']
        world_pt_np = np.array(corr['world_point'])
        
        # Get camera pose and rotation (R_cam_to_world)
        cam_position = poses[cam_idx, :3]
        R_cam_to_world = axis_angle_to_matrix(poses[cam_idx, 3:6].unsqueeze(0))[0]
        
        # Compute projected pixel (where the world point projects to)
        projected_pixel = project_point(world_pt, cam_position, R_cam_to_world, fx, fy, cx, cy)[0].cpu().numpy()
        augmented_corr['projected_pixel'] = projected_pixel.tolist()
        
        # Compute backprojected point (where the pixel ray intersects the height plane)
        target_height = corr['world_point'][2]
        backprojected_pt = backproject_pixel_to_height_plane(
            pixel, poses[cam_idx], target_height, fx, fy, cx, cy
        )
        
        if backprojected_pt is not None:
            augmented_corr['backprojected_point'] = backprojected_pt
        
        # Compute height-agnostic backprojected point
        # This is the point ON THE PIXEL RAY that is closest to a vertical ray through the world point's x,y
        cam_position_np = cam_position.cpu().numpy() if torch.is_tensor(cam_position) else np.array(cam_position)
        R_cam_to_world_np = R_cam_to_world.cpu().numpy() if torch.is_tensor(R_cam_to_world) else np.array(R_cam_to_world)
        
        # Get pixel ray in world coordinates
        u, v = pixel
        ray_cam = np.array([(u - cx) / fx, (v - cy) / fy, 1.0])
        ray_cam = ray_cam / np.linalg.norm(ray_cam)
        # Transform from camera to world: ray_world = R_cam_to_world @ ray_cam
        ray_world = R_cam_to_world_np @ ray_cam
        
        # Define vertical ray through world point's x,y position
        vertical_ray_origin = np.array([world_pt_np[0], world_pt_np[1], 0.0])
        vertical_ray_direction = np.array([0.0, 0.0, 1.0])
        
        # Find the point ON THE PIXEL RAY (not midpoint) that is closest to the vertical ray
        # This point will lie on the pixel ray, so it should reproject to the original pixel
        height_agnostic_pt = closest_point_on_ray_to_ray(
            cam_position_np, ray_world, 
            vertical_ray_origin, vertical_ray_direction
        )
        
        augmented_corr['height_agnostic_backprojected_point'] = height_agnostic_pt.tolist()
        
        # SANITY CHECK: Backprojected points should reproject to the original pixel
        # Check backprojected_point
        if backprojected_pt is not None:
            bp_tensor = torch.tensor([backprojected_pt], dtype=poses.dtype, device=poses.device)
            reprojected_bp = project_point(bp_tensor, cam_position, R_cam_to_world, fx, fy, cx, cy)[0].cpu().numpy()
            reproj_error_bp = np.linalg.norm(reprojected_bp - np.array(pixel))
            if reproj_error_bp > 1.0:  # More than 1 pixel error
                print(f"WARNING: backprojected_point for GCP {cam_idx} has large reprojection error: {reproj_error_bp:.2f} pixels")
        
        # Check height_agnostic_backprojected_point
        hab_tensor = torch.tensor([height_agnostic_pt], dtype=poses.dtype, device=poses.device)
        reprojected_hab = project_point(hab_tensor, cam_position, R_cam_to_world, fx, fy, cx, cy)[0].cpu().numpy()
        reproj_error_hab = np.linalg.norm(reprojected_hab - np.array(pixel))
        if reproj_error_hab > 1.0:  # More than 1 pixel error
            print(f"WARNING: height_agnostic_backprojected_point for GCP {cam_idx} has large reprojection error: {reproj_error_hab:.2f} pixels")
        
        augmented_corrs.append(augmented_corr)
    
    return augmented_corrs

def triangulate_from_pixels(pixel1, pixel2, pose1, pose2, fx, fy, cx, cy):
    """
    Triangulate 3D world position from two pixel observations and camera poses.
    
    Args:
        pixel1: [u, v] pixel in image 1
        pixel2: [u, v] pixel in image 2
        pose1: Camera pose 1 [x, y, z, rx, ry, rz]
        pose2: Camera pose 2 [x, y, z, rx, ry, rz]
        fx, fy, cx, cy: Camera intrinsics
    
    Returns:
        3D world position [x, y, z] as list
    """
    # Extract camera positions and rotations
    pos1 = pose1[:3].cpu().numpy() if torch.is_tensor(pose1) else np.array(pose1[:3])
    pos2 = pose2[:3].cpu().numpy() if torch.is_tensor(pose2) else np.array(pose2[:3])
    
    if torch.is_tensor(pose1):
        R1_cam_to_world = axis_angle_to_matrix(pose1[3:6].unsqueeze(0))[0].cpu().numpy()
    else:
        R1_cam_to_world = axis_angle_to_matrix(torch.tensor(pose1[3:6]).unsqueeze(0))[0].cpu().numpy()
    
    if torch.is_tensor(pose2):
        R2_cam_to_world = axis_angle_to_matrix(pose2[3:6].unsqueeze(0))[0].cpu().numpy()
    else:
        R2_cam_to_world = axis_angle_to_matrix(torch.tensor(pose2[3:6]).unsqueeze(0))[0].cpu().numpy()
    
    # Unproject pixels to rays in camera coordinates
    ray1_cam = np.array([
        (pixel1[0] - cx) / fx,
        (pixel1[1] - cy) / fy,
        1.0
    ])
    
    ray2_cam = np.array([
        (pixel2[0] - cx) / fx,
        (pixel2[1] - cy) / fy,
        1.0
    ])
    
    # Normalize rays
    ray1_cam = ray1_cam / np.linalg.norm(ray1_cam)
    ray2_cam = ray2_cam / np.linalg.norm(ray2_cam)
    
    # Transform rays to world coordinates
    ray1_world = R1_cam_to_world @ ray1_cam
    ray2_world = R2_cam_to_world @ ray2_cam
    
    # Triangulate: find closest point between the two rays
    triangulated_point = closest_point_between_rays(pos1, ray1_world, pos2, ray2_world)
    
    return triangulated_point.tolist()

def augment_image_correspondences_with_epipolar_errors(img_corrs, poses, fx, fy, cx, cy, inlier_mask=None):
    """
    Augment image correspondences with epipolar error metrics, triangulated 3D position, and inlier status.
    
    Args:
        img_corrs: List of image correspondence dictionaries
        poses: Camera poses tensor [N, 6]
        fx, fy, cx, cy: Camera intrinsics
        inlier_mask: Optional boolean list indicating which correspondences are inliers
    
    Returns:
        List of augmented image correspondences
    """
    augmented_corrs = []
    
    for i, corr in enumerate(img_corrs):
        # Create a copy to avoid modifying the original
        augmented_corr = corr.copy()
        
        idx1 = corr['image_index1']
        idx2 = corr['image_index2']
        pixel1 = corr['pixel1']
        pixel2 = corr['pixel2']
        
        # Compute closest points on epipolar lines
        closest_epi1, closest_epi2 = compute_epipolar_line_error(
            pixel1, pixel2, poses[idx1], poses[idx2], fx, fy, cx, cy
        )
        
        augmented_corr['closest_epipolar_point1'] = closest_epi1
        augmented_corr['closest_epipolar_point2'] = closest_epi2
        
        # Triangulate 3D world position
        triangulated_point = triangulate_from_pixels(
            pixel1, pixel2, poses[idx1], poses[idx2], fx, fy, cx, cy
        )
        
        augmented_corr['triangulated_point'] = triangulated_point
        
        # Add inlier status if mask was provided
        if inlier_mask is not None:
            augmented_corr['is_inlier'] = bool(inlier_mask[i])
        
        augmented_corrs.append(augmented_corr)
    
    return augmented_corrs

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
        # FIX: rot is camera-to-world, so to transform direction: dir_world = rot @ dir_cam
        ray_world = rot @ ray_cam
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

def closest_point_between_rays(o1, d1, o2, d2):
    """
    Find the closest point between two 3D rays (triangulation).
    
    Args:
        o1: Origin of first ray [3]
        d1: Direction of first ray [3]
        o2: Origin of second ray [3]
        d2: Direction of second ray [3]
    
    Returns:
        Closest point as the midpoint between the two rays [3]
    """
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

def closest_point_on_ray_to_ray(o1, d1, o2, d2):
    """
    Find the point on ray 1 that is closest to ray 2.
    
    This is different from closest_point_between_rays which returns the midpoint.
    This function returns the actual point ON ray 1.
    
    Args:
        o1: Origin of first ray [3]
        d1: Direction of first ray [3]
        o2: Origin of second ray [3]
        d2: Direction of second ray [3]
    
    Returns:
        Point on ray 1 that is closest to ray 2 [3]
    """
    d1 = d1 / np.linalg.norm(d1)
    d2 = d2 / np.linalg.norm(d2)
    cross = np.cross(d1, d2)
    denom = np.linalg.norm(cross)**2
    
    if denom < 1e-8:
        # Rays are parallel - project o2 onto ray 1
        t1 = np.dot(o2 - o1, d1)
        return o1 + t1 * d1
    
    t = o2 - o1
    t1 = np.linalg.det(np.stack([t, d2, cross], axis=0)) / denom
    p1 = o1 + t1 * d1
    return p1

def triangulate_correspondence(
    cam_idx, pixel_this, idx_other, pixel_other, poses, fx, fy, cx, cy
):
    """
    Triangulate the 3D position of a correspondence from two camera views.
    
    Args:
        cam_idx: Index of first camera
        pixel_this: Pixel coordinates in first camera [u, v]
        idx_other: Index of second camera
        pixel_other: Pixel coordinates in second camera [u, v]
        poses: Camera poses [N, 6]
        fx, fy, cx, cy: Camera intrinsics
    
    Returns:
        3D point in world coordinates [3]
    """
    # Get camera poses
    pos_this = poses[cam_idx, :3].cpu().numpy()
    rot_this = axis_angle_to_matrix(poses[cam_idx, 3:6].unsqueeze(0))[0].cpu().numpy()
    pos_other = poses[idx_other, :3].cpu().numpy()
    rot_other = axis_angle_to_matrix(poses[idx_other, 3:6].unsqueeze(0))[0].cpu().numpy()
    
    # Convert pixels to rays in camera coordinates
    u_this, v_this = pixel_this
    u_other, v_other = pixel_other
    
    ray_cam_this = np.array([(u_this - cx) / fx, (v_this - cy) / fy, 1.0])
    ray_cam_other = np.array([(u_other - cx) / fx, (v_other - cy) / fy, 1.0])
    
    # Transform rays to world coordinates
    # FIX: rot is camera-to-world, so to transform direction: dir_world = rot @ dir_cam
    ray_world_this = rot_this @ ray_cam_this
    ray_world_other = rot_other @ ray_cam_other
    
    # Triangulate using closest point between rays
    point_3d = closest_point_between_rays(pos_this, ray_world_this, pos_other, ray_world_other)
    
    return point_3d

def compute_epipolar_error_for_correspondence(
    cam_idx, pixel_this, pixel_other, idx_other, poses, fx, fy, cx, cy
):
    """
    Compute epipolar error for a single correspondence using the sampson distance.
    
    This measures how well the correspondence satisfies the epipolar constraint.
    Returns the distance in pixels.
    """
    pos_other = poses[idx_other, :3].cpu().numpy()
    rot_other = axis_angle_to_matrix(poses[idx_other, 3:6].unsqueeze(0))[0].cpu().numpy()
    pos_this = poses[cam_idx, :3].cpu().numpy()
    rot_this = axis_angle_to_matrix(poses[cam_idx, 3:6].unsqueeze(0))[0].cpu().numpy()
    
    # Create camera matrices K
    K = np.array([
        [fx, 0, cx],
        [0, fy, cy],
        [0, 0, 1]
    ])
    K_inv = np.linalg.inv(K)
    
    # Compute Essential matrix: E = [t]_x * R
    # where R is rotation from other to this, t is translation from other to this
    R_other_to_this = rot_this @ rot_other.T
    t_other_to_this = rot_this @ (pos_this - pos_other)
    
    # Skew-symmetric matrix for cross product
    t_x = np.array([
        [0, -t_other_to_this[2], t_other_to_this[1]],
        [t_other_to_this[2], 0, -t_other_to_this[0]],
        [-t_other_to_this[1], t_other_to_this[0], 0]
    ])
    
    E = t_x @ R_other_to_this
    
    # Fundamental matrix: F = K^-T * E * K^-1
    F = K_inv.T @ E @ K_inv
    
    # Convert pixels to homogeneous coordinates
    u_other, v_other = pixel_other
    u_this, v_this = pixel_this
    
    p_other = np.array([u_other, v_other, 1.0])
    p_this = np.array([u_this, v_this, 1.0])
    
    # Epipolar constraint: p_this^T * F * p_other = 0
    # For debugging, let's compute this
    constraint_value = p_this.T @ F @ p_other
    
    # Compute Sampson distance (symmetric epipolar error)
    # This is more robust than simple point-to-line distance
    Fp = F @ p_other
    FTp = F.T @ p_this
    
    # Sampson distance
    sampson = (constraint_value ** 2) / (Fp[0]**2 + Fp[1]**2 + FTp[0]**2 + FTp[1]**2)
    
    return np.sqrt(abs(sampson))

def generate_per_camera_results(
    true_poses,
    recovered_poses,
    ground_corrs,
    img_corrs,
    fx, fy, cx, cy,
    image_width, image_height,
    output_dir="camera_results"
):
    """
    Generate detailed per-camera error analysis files.
    
    Args:
        true_poses: True camera poses [N, 6]
        recovered_poses: Recovered camera poses [N, 6]
        ground_corrs: List of ground correspondences
        img_corrs: List of image correspondences
        fx, fy, cx, cy: Camera intrinsics
        image_width, image_height: Image dimensions
        output_dir: Directory to save per-camera results
    """
    os.makedirs(output_dir, exist_ok=True)
    N = true_poses.shape[0]
    
    for cam_idx in range(N):
        camera_results = {
            "camera_index": cam_idx,
            "footprint_corner_errors": [],
            "ground_correspondences": [],
            "image_correspondences": []
        }
        
        # 1. Footprint corner errors
        true_footprint = compute_camera_footprint_polygon(true_poses, cam_idx, fx, fy, cx, cy, image_width, image_height)
        recovered_footprint = compute_camera_footprint_polygon(recovered_poses, cam_idx, fx, fy, cx, cy, image_width, image_height)
        
        if true_footprint is not None and recovered_footprint is not None:
            true_coords = np.array(true_footprint.exterior.coords)[:-1]
            recovered_coords = np.array(recovered_footprint.exterior.coords)[:-1]
            
            if len(true_coords) == len(recovered_coords):
                for i, (true_pt, rec_pt) in enumerate(zip(true_coords, recovered_coords)):
                    error = np.linalg.norm(true_pt - rec_pt)
                    camera_results["footprint_corner_errors"].append({
                        "corner_index": i,
                        "true_position": true_pt.tolist(),
                        "recovered_position": rec_pt.tolist(),
                        "error_m": float(error)
                    })
        
        # 2. Ground correspondence errors
        for corr in ground_corrs:
            if corr['image_index'] == cam_idx:
                # Original pixel coordinates
                observed_pixel = corr['pixel']
                
                # Reproject 3D point using recovered pose
                world_pt = torch.tensor(corr['world_point'], dtype=recovered_poses.dtype, device=recovered_poses.device).unsqueeze(0)
                cam_pos = recovered_poses[cam_idx, :3]
                cam_rot = axis_angle_to_matrix(recovered_poses[cam_idx, 3:6].unsqueeze(0))[0]
                
                reprojected_pixel = project_point(world_pt, cam_pos, cam_rot, fx, fy, cx, cy)[0].cpu().numpy()
                
                # Calculate error
                error = np.linalg.norm(np.array(observed_pixel) - reprojected_pixel)
                
                camera_results["ground_correspondences"].append({
                    "world_point": corr['world_point'],
                    "observed_pixel": observed_pixel,
                    "reprojected_pixel": reprojected_pixel.tolist(),
                    "error_pixels": float(error),
                    "error_u": float(reprojected_pixel[0] - observed_pixel[0]),
                    "error_v": float(reprojected_pixel[1] - observed_pixel[1])
                })
        
        # 3. Image correspondence epipolar errors
        for corr in img_corrs:
            # Check if this camera is involved in the correspondence
            if corr['image_index1'] == cam_idx or corr['image_index2'] == cam_idx:
                if corr['image_index1'] == cam_idx:
                    # This camera is image 1
                    pixel_this = corr['pixel1']
                    pixel_other = corr['pixel2']
                    idx_other = corr['image_index2']
                    corr_type = "image1"
                else:
                    # This camera is image 2
                    pixel_this = corr['pixel2']
                    pixel_other = corr['pixel1']
                    idx_other = corr['image_index1']
                    corr_type = "image2"
                
                # Compute epipolar error with RECOVERED poses
                epipolar_error_recovered = compute_epipolar_error_for_correspondence(
                    cam_idx, pixel_this, pixel_other, idx_other, recovered_poses, fx, fy, cx, cy
                )
                
                # Compute epipolar error with TRUE poses
                epipolar_error_true = compute_epipolar_error_for_correspondence(
                    cam_idx, pixel_this, pixel_other, idx_other, true_poses, fx, fy, cx, cy
                )
                
                # Triangulate 3D position with RECOVERED poses
                point_3d_recovered = triangulate_correspondence(
                    cam_idx, pixel_this, idx_other, pixel_other, recovered_poses, fx, fy, cx, cy
                )
                
                # Triangulate 3D position with TRUE poses
                point_3d_true = triangulate_correspondence(
                    cam_idx, pixel_this, idx_other, pixel_other, true_poses, fx, fy, cx, cy
                )
                
                camera_results["image_correspondences"].append({
                    "correspondence_type": corr_type,
                    "pixel_in_this_image": pixel_this,
                    "pixel_in_other_image": pixel_other,
                    "other_image_index": idx_other,
                    "epipolar_error_pixels_recovered": float(epipolar_error_recovered),
                    "epipolar_error_pixels_true": float(epipolar_error_true),
                    "triangulated_position_recovered": point_3d_recovered.tolist(),
                    "triangulated_z_recovered": float(point_3d_recovered[2]),
                    "triangulated_position_true": point_3d_true.tolist(),
                    "triangulated_z_true": float(point_3d_true[2])
                })
        
        # Save results
        output_file = os.path.join(output_dir, f"camera_{cam_idx:03d}_results.json")
        with open(output_file, 'w') as f:
            json.dump(camera_results, f, indent=2)
        
        print(f"  Saved camera {cam_idx} detailed results")
    
    print(f"\nAll per-camera results saved to: {output_dir}/")

def solve_problem(
    problem_file: str,
    optimiser_type: str = 'adam',
    lr: float = 1e-2,
    pose_position_weight: float = 1.0,
    pose_orientation_weight: float = 1.0,
    ground_corr_weight: float = 1.0,
    img_corr_weight: float = 1.0,
    constant_velocity_weight: float = 1.0,
    terrain_consistency_weight: float = 0.0,
    img_corr_batch_size: int = None,
    max_iters: int = 1000,
    min_lr: float = None,
    show_visualization: bool = True,
    save_results: bool = True,
    save_per_camera_results: bool = True,
    use_warmup: bool = True,
    warmup_iters: int = 10,
    warmup_start_lr: float = 1e-6,
    use_backtracking: bool = True,
    backtrack_threshold: float = 1.1,
    backtrack_lr_factor: float = 0.5
):
    """
    Solve a camera pose optimization problem and provide comprehensive analysis.
    
    Args:
        problem_file: Path to the problem JSON file
        optimiser_type: Type of optimizer ('adam' or 'lbfgs')
        lr: Target learning rate
        pose_position_weight: Weight for position prior loss
        pose_orientation_weight: Weight for orientation prior loss
        ground_corr_weight: Weight for ground correspondence loss
        img_corr_weight: Weight for image correspondence loss
        constant_velocity_weight: Weight for constant velocity prior loss
        terrain_consistency_weight: Weight for terrain consistency loss (encourages level terrain)
        img_corr_batch_size: Number of image correspondences to sample per iteration (for speed)
        max_iters: Maximum number of optimization iterations
        min_lr: Minimum learning rate threshold for early termination (optional)
        show_visualization: Whether to show the visualization plot
        save_results: Whether to save results to disk
        save_per_camera_results: Whether to save detailed per-camera error analysis
        use_warmup: Whether to use learning rate warmup (prevents divergence from good solutions)
        warmup_iters: Number of iterations for warmup phase
        warmup_start_lr: Starting learning rate for warmup
        use_backtracking: Whether to reject steps that increase loss and reduce LR
        backtrack_threshold: Reject steps that increase loss by more than this factor
        backtrack_lr_factor: Factor to reduce LR by when backtracking (e.g., 0.5 = halve it)
    """
    
    # Load problem
    print(f"Loading problem from: {problem_file}")
    problem_data = load_problem(problem_file, verbose=True)
    
    # Extract data (unified format)
    nominal_poses = problem_data['poses']  # Current/initial poses to optimize from
    ground_truth_poses = problem_data['ground_truth_poses']  # May be None
    ground_corrs = problem_data['ground_correspondences']
    img_corrs = problem_data['image_correspondences']
    metadata = problem_data['metadata']
    image_paths = problem_data.get('image_paths')
    overlapping_pairs = problem_data.get('overlapping_pairs')
    optimization_history = problem_data.get('optimization_history', [])
    coordinate_system = problem_data.get('coordinate_system')
    masked_gcp_images = problem_data.get('masked_ground_correspondence_images', [])
    
    print(f"\nProblem: {metadata['problem_name']}")
    print(f"Cameras: {metadata['num_cameras']}")
    print(f"Ground correspondences: {metadata['num_ground_correspondences']}")
    print(f"Image correspondences: {metadata['num_image_correspondences']}")
    if masked_gcp_images:
        num_masked_gcps = sum(1 for gc in ground_corrs if gc['image_index'] in masked_gcp_images)
        print(f"Masked GCP images: {masked_gcp_images} ({num_masked_gcps} GCPs masked)")
    if ground_truth_poses is not None:
        print(f"Ground truth: Available")
    if optimization_history:
        print(f"Previous optimizations: {len(optimization_history)} runs")
    
    # Run optimization
    print(f"\nRunning optimization...")
    optimiser = CameraPoseOptimiser(
        init_poses=nominal_poses,
        ground_corrs=ground_corrs,
        img_corrs=img_corrs,
        optimiser_type=optimiser_type,
        lr=lr,
        pose_position_weight=pose_position_weight,
        pose_orientation_weight=pose_orientation_weight,
        constant_velocity_weight=constant_velocity_weight,
        ground_corr_weight=ground_corr_weight,
        img_corr_weight=img_corr_weight,
        terrain_consistency_weight=terrain_consistency_weight,
        img_corr_batch_size=img_corr_batch_size,
        max_iters=max_iters,
        min_lr=min_lr,
        masked_gcp_images=masked_gcp_images,
        use_warmup=use_warmup,
        warmup_iters=warmup_iters,
        warmup_start_lr=warmup_start_lr,
        use_backtracking=use_backtracking,
        backtrack_threshold=backtrack_threshold,
        backtrack_lr_factor=backtrack_lr_factor
    )
    
    start_time = time.time()
    interrupted = False
    try:
        recovered_poses, final_losses, img_corr_inlier_mask = optimiser.optimise()
    except KeyboardInterrupt:
        print("\n" + "="*60)
        print("[INTERRUPTED] Optimization interrupted by user (Ctrl-C)")
        print("="*60)
        interrupted = True
        # Get the best checkpoint from the optimizer
        recovered_poses = optimiser.poses.detach().clone()
        final_losses = optimiser.best_losses_tuple if hasattr(optimiser, 'best_losses_tuple') else None
        img_corr_inlier_mask = optimiser.img_corr_inlier_mask
        print("[INFO] Using best checkpoint from optimization before interruption")
        if save_results:
            print("[INFO] Results will still be saved to file")
    
    optimization_time = time.time() - start_time
    
    # DEBUG: Check what we got back from optimizer
    status_msg = "INTERRUPTED" if interrupted else "COMPLETED"
    print(f"\n[DEBUG] Recovered poses after optimization ({status_msg}):")
    print(f"[DEBUG] Type: {type(recovered_poses)}, Device: {recovered_poses.device}, Shape: {recovered_poses.shape}")
    print(f"[DEBUG] First camera position: {recovered_poses[0, :3]}")
    print(f"[DEBUG] Nominal device: {nominal_poses.device}, First camera position: {nominal_poses[0, :3]}")
    diff = (recovered_poses[0, :3].cpu() - nominal_poses[0, :3].cpu()).numpy()
    print(f"[DEBUG] Difference (recovered - nominal): dX={diff[0]:.6f}m, dY={diff[1]:.6f}m, dZ={diff[2]:.6f}m")
    print(f"[DEBUG] Optimization time: {optimization_time:.2f} seconds")
    
    if final_losses is not None:
        print(f"\nLoss at RECOVERED poses:")
        print(f"  Total: {float(final_losses[0]):.6f}")
        print(f"  Position prior: {float(final_losses[1]):.6f}")
        print(f"  Orientation prior: {float(final_losses[2]):.6f}")
        print(f"  Ground correspondence: {float(final_losses[3]):.6f}")
        print(f"  Image coplanarity: {float(final_losses[4]):.6f}")
        print(f"  Constant velocity: {float(final_losses[5]):.6f}")
    else:
        print(f"\n[WARNING] Loss information not available (optimization interrupted too early)")
    
    if ground_truth_poses is not None:
        # Evaluate loss at ground truth poses for comparison (if available)
        true_total, true_pos, true_ori, true_ground, true_img, true_cv = None, None, None, None, None, None
        print(f"\n" + "="*60)
        print("LOSS EVALUATION AT GROUND TRUTH POSES")
        print("="*60)
        
        # Create temporary optimiser to evaluate loss at true poses
        # Use all correspondences for accurate evaluation (no batching)
        temp_optimiser = CameraPoseOptimiser(
            init_poses=nominal_poses,
            ground_corrs=ground_corrs,
            img_corrs=img_corrs,
            optimiser_type='adam',
            lr=lr,
            terrain_consistency_weight=terrain_consistency_weight,
            img_corr_batch_size=None,  # Use all correspondences for ground truth eval
            pose_position_weight=pose_position_weight,
            pose_orientation_weight=pose_orientation_weight,
            ground_corr_weight=ground_corr_weight,
            img_corr_weight=img_corr_weight,
            max_iters=1,
            min_lr=min_lr
        )
        
        # Transform true_poses to the same scaled relative coordinate system as the optimizer
        true_poses_relative = ground_truth_poses.clone().to(temp_optimiser.device)
        true_poses_relative[:, :3] -= temp_optimiser.position_origin
        true_poses_relative[:, :3] /= temp_optimiser.position_scale
        true_poses_relative[:, 3:6] *= temp_optimiser.orientation_scale
        
        temp_optimiser.poses.data = true_poses_relative
        true_total, true_pos, true_ori, true_ground, true_img, true_cv = temp_optimiser.loss()
    
        print(f"Loss at GROUND TRUTH poses:")
        print(f"  Total: {float(true_total):.6f}")
        print(f"  Position prior: {float(true_pos):.6f}")
        print(f"  Orientation prior: {float(true_ori):.6f}")
        print(f"  Ground correspondence: {float(true_ground):.6f}")
        print(f"  Image coplanarity: {float(true_img):.6f}")
        print(f"  Constant velocity: {float(true_cv):.6f}")
        print(f"\nLoss difference (recovered - true):")
        print(f"  Total: {float(final_losses[0] - true_total):.6f}")
        print(f"  Position prior: {float(final_losses[1] - true_pos):.6f}")
        print(f"  Orientation prior: {float(final_losses[2] - true_ori):.6f}")
        print(f"  Ground correspondence: {float(final_losses[3] - true_ground):.6f}")
        print(f"  Image coplanarity: {float(final_losses[4] - true_img):.6f}")
        print(f"  Constant velocity: {float(final_losses[5] - true_cv):.6f}")
        if true_total < final_losses[0]:
            print(f"\n✓ TRUE poses give LOWER loss than recovered poses")
            print(f"  This suggests an OPTIMIZATION problem")
        else:
            print(f"\n✗ TRUE poses give HIGHER loss than recovered poses")
            print(f"  This suggests a LOSS MODELING problem")
    else:
        print(f"\n[INFO] Ground truth not available, skipping ground truth loss evaluation")
   
    
    

    
    # Footprint and error analysis (depends on ground truth)
    fx, fy, cx, cy = get_intrinsics()
    IMAGE_WIDTH = int(cx * 2)
    IMAGE_HEIGHT = int(cy * 2)
    
    # Initialize variables for metrics
    true_area, nominal_area, recovered_area = None, None, None
    iou_true_recovered, iou_true_nominal = None, None
    nominal_median, nominal_mean, nominal_max = None, None, None
    recovered_median, recovered_mean, recovered_max = None, None, None
    
    if ground_truth_poses is not None:
        print(f"\n" + "="*60)
        print("FOOTPRINT ANALYSIS")
        print("="*60)
        
        true_total_footprint = compute_total_footprint(ground_truth_poses, fx, fy, cx, cy, IMAGE_WIDTH, IMAGE_HEIGHT)
        recovered_total_footprint = compute_total_footprint(recovered_poses, fx, fy, cx, cy, IMAGE_WIDTH, IMAGE_HEIGHT)
        nominal_total_footprint = compute_total_footprint(nominal_poses, fx, fy, cx, cy, IMAGE_WIDTH, IMAGE_HEIGHT)
        
        true_area = true_total_footprint.area if true_total_footprint else 0.0
        recovered_area = recovered_total_footprint.area if recovered_total_footprint else 0.0
        nominal_area = nominal_total_footprint.area if nominal_total_footprint else 0.0
        
        print(f"Ground truth total footprint area: {true_area:.2f} m²")
        print(f"Nominal poses total footprint area: {nominal_area:.2f} m²")
        print(f"Recovered poses total footprint area: {recovered_area:.2f} m²")
        print(f"Area difference (nominal - ground truth): {nominal_area - true_area:.2f} m²")
        print(f"Area difference (recovered - ground truth): {recovered_area - true_area:.2f} m²")
        
        if true_area > 0:
            nominal_percent_diff = ((nominal_area - true_area) / true_area) * 100
            recovered_percent_diff = ((recovered_area - true_area) / true_area) * 100
            print(f"Area percentage difference (nominal vs ground truth): {nominal_percent_diff:+.2f}%")
            print(f"Area percentage difference (recovered vs ground truth): {recovered_percent_diff:+.2f}%")
        
        iou_true_recovered = calculate_iou(true_total_footprint, recovered_total_footprint)
        iou_true_nominal = calculate_iou(true_total_footprint, nominal_total_footprint)
        
        print(f"Intersection over Union (ground truth vs recovered): {iou_true_recovered:.4f}")
        print(f"Intersection over Union (ground truth vs nominal): {iou_true_nominal:.4f}")
        
        if iou_true_recovered > iou_true_nominal:
            improvement = iou_true_recovered - iou_true_nominal
            print(f"✓ Optimization improved IoU by: {improvement:.4f}")
        else:
            degradation = iou_true_nominal - iou_true_recovered
            print(f"✗ Optimization degraded IoU by: {degradation:.4f}")
        
        # Position error analysis
        print(f"\n" + "="*60)
        print("POSITION ERROR ANALYSIS")
        print("="*60)
        
        nominal_errors = calculate_footprint_corner_errors(ground_truth_poses, nominal_poses, fx, fy, cx, cy, IMAGE_WIDTH, IMAGE_HEIGHT)
        recovered_errors = calculate_footprint_corner_errors(ground_truth_poses, recovered_poses, fx, fy, cx, cy, IMAGE_WIDTH, IMAGE_HEIGHT)
        
        nominal_median = np.median(nominal_errors)
        nominal_mean = np.mean(nominal_errors)
        nominal_max = np.max(nominal_errors)
        
        recovered_median = np.median(recovered_errors)
        recovered_mean = np.mean(recovered_errors)
        recovered_max = np.max(recovered_errors)
        
        print("Footprint corner position errors (nominal vs ground truth):")
        print(f"  Median: {nominal_median:.3f} m")
        print(f"  Mean:   {nominal_mean:.3f} m")
        print(f"  Max:    {nominal_max:.3f} m")
        
        print("\nFootprint corner position errors (recovered vs ground truth):")
        print(f"  Median: {recovered_median:.3f} m")
        print(f"  Mean:   {recovered_mean:.3f} m")
        print(f"  Max:    {recovered_max:.3f} m")
        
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
    else:
        print(f"\n[INFO] Ground truth not available, skipping footprint and error analysis")
    
    # Save results in unified format (update poses and append to history)
    if save_results:
        print(f"\n" + "="*60)
        print("SAVING RESULTS")
        print("="*60)
        
        # Build optimization result to append to history
        optimization_result = {
            'optimizer_parameters': {
                "optimiser_type": optimiser_type,
                "lr": lr,
                "pose_position_weight": pose_position_weight,
                "pose_orientation_weight": pose_orientation_weight,
                "ground_corr_weight": ground_corr_weight,
                "img_corr_weight": img_corr_weight,
                "constant_velocity_weight": constant_velocity_weight,
                "max_iters": max_iters
            },
            'losses': {
                "total": float(final_losses[0]),
                "position": float(final_losses[1]),
                "orientation": float(final_losses[2]),
                "ground_correspondence": float(final_losses[3]),
                "image_correspondence": float(final_losses[4]),
                "constant_velocity": float(final_losses[5])
            },
            'convergence_info': {
                'converged': True,  # Assumes it ran to completion
                'num_iterations': max_iters,
                'computation_time_seconds': optimization_time
            }
        }
        
        # Add metrics if ground truth is available
        if ground_truth_poses is not None:
            optimization_result['metrics'] = {
                'position_errors': {
                    'mean': float(recovered_mean) if recovered_mean is not None else None,
                    'median': float(recovered_median) if recovered_median is not None else None,
                    'max': float(recovered_max) if recovered_max is not None else None
                },
                'footprint_analysis': {
                    'recovered_area': float(recovered_area) if recovered_area is not None else None,
                    'ground_truth_area': float(true_area) if true_area is not None else None,
                    'iou': float(iou_true_recovered) if iou_true_recovered is not None else None
                }
            }
            
            # Add ground truth losses
            optimization_result['ground_truth_losses'] = {
                "total": float(true_total) if true_total is not None else None,
                "position": float(true_pos) if true_pos is not None else None,
                "orientation": float(true_ori) if true_ori is not None else None,
                "ground_correspondence": float(true_ground) if true_ground is not None else None,
                "image_correspondence": float(true_img) if true_img is not None else None,
                "constant_velocity": float(true_cv) if true_cv is not None else None
            }
        
        # Convert poses to both formats for comprehensive output
        print(f"[INFO] Converting poses to both axis-angle and forward/up vector formats for output")
        
        # Primary format: axis-angle (for optimization and compatibility)
        poses_axis_angle = recovered_poses.cpu().numpy().tolist()
        ground_truth_poses_axis_angle = ground_truth_poses.cpu().numpy().tolist() if ground_truth_poses is not None else None
        
        # Secondary format: forward/up vectors (for debugging and visualization)
        poses_forward_up = axis_angle_to_forward_up(recovered_poses)
        ground_truth_poses_forward_up = axis_angle_to_forward_up(ground_truth_poses) if ground_truth_poses is not None else None
        
        # Augment ground correspondences with projection and backprojection information
        print(f"[INFO] Computing projected pixels, backprojected points, and height-agnostic backprojected points for ground correspondences")
        augmented_ground_corrs = augment_ground_correspondences_with_projections(
            ground_corrs, recovered_poses, fx, fy, cx, cy
        )
        
        # Augment image correspondences with epipolar error information
        # Only compute metrics for the sampled correspondences used in optimization
        print(f"[INFO] Computing epipolar errors and inlier status for sampled image correspondences")
        sampled_img_corrs = [img_corrs[i] for i in optimiser.sampled_img_corr_indices]
        sampled_inlier_mask = img_corr_inlier_mask if img_corr_inlier_mask is not None else None
        augmented_sampled_img_corrs = augment_image_correspondences_with_epipolar_errors(
            sampled_img_corrs, recovered_poses, fx, fy, cx, cy, inlier_mask=sampled_inlier_mask
        )
        
        # Create full augmented list with only sampled correspondences having new metrics
        full_augmented_img_corrs = []
        sampled_idx_set = set(optimiser.sampled_img_corr_indices)
        for i, corr in enumerate(img_corrs):
            if i in sampled_idx_set:
                # This correspondence was sampled, use augmented version
                sampled_idx = list(sampled_idx_set).index(i)
                full_augmented_img_corrs.append(augmented_sampled_img_corrs[sampled_idx])
            else:
                # This correspondence was not sampled, keep original (remove any stale metrics)
                clean_corr = {k: v for k, v in corr.items() 
                             if k not in ['is_inlier', 'closest_epipolar_point1', 'closest_epipolar_point2', 'triangulated_point']}
                full_augmented_img_corrs.append(clean_corr)
        
        augmented_img_corrs = full_augmented_img_corrs
        
        # Print summary of image correspondence quality
        if img_corr_inlier_mask is not None:
            num_inliers = np.sum(img_corr_inlier_mask)
            num_outliers = len(img_corr_inlier_mask) - num_inliers
            print(f"[INFO] Image correspondences: {num_inliers} inliers, {num_outliers} outliers ({100*num_outliers/len(img_corr_inlier_mask):.1f}% rejected)")
        
        # Compute epipolar error statistics
        # Only compute for correspondences that have the diagnostic fields (sampled ones)
        epipolar_errors_1 = []
        epipolar_errors_2 = []
        inlier_errors_1 = []
        inlier_errors_2 = []
        outlier_errors_1 = []
        outlier_errors_2 = []
        
        for corr in augmented_img_corrs:
            if 'closest_epipolar_point1' in corr and 'closest_epipolar_point2' in corr:
                error1 = np.linalg.norm(np.array(corr['pixel1']) - np.array(corr['closest_epipolar_point1']))
                error2 = np.linalg.norm(np.array(corr['pixel2']) - np.array(corr['closest_epipolar_point2']))
                epipolar_errors_1.append(error1)
                epipolar_errors_2.append(error2)
                
                # Separate into inliers and outliers
                is_inlier = corr.get('is_inlier', True)
                if is_inlier:
                    inlier_errors_1.append(error1)
                    inlier_errors_2.append(error2)
                else:
                    outlier_errors_1.append(error1)
                    outlier_errors_2.append(error2)
        
        if epipolar_errors_1 and epipolar_errors_2:
            errors_1_np = np.array(epipolar_errors_1)
            errors_2_np = np.array(epipolar_errors_2)
            print(f"[INFO] Epipolar errors (sampled {len(epipolar_errors_1)} correspondences)")
            print(f"[INFO]   Image 1: mean={np.mean(errors_1_np):.2f} px, median={np.median(errors_1_np):.2f} px, max={np.max(errors_1_np):.2f} px")
            print(f"[INFO]   Image 2: mean={np.mean(errors_2_np):.2f} px, median={np.median(errors_2_np):.2f} px, max={np.max(errors_2_np):.2f} px")
            
            if inlier_errors_1 and inlier_errors_2:
                print(f"[INFO] Inlier epipolar errors ({len(inlier_errors_1)} correspondences): image1 mean={np.mean(inlier_errors_1):.2f} px, image2 mean={np.mean(inlier_errors_2):.2f} px")
            if outlier_errors_1 and outlier_errors_2:
                print(f"[INFO] Outlier epipolar errors ({len(outlier_errors_1)} correspondences): image1 mean={np.mean(outlier_errors_1):.2f} px, image2 mean={np.mean(outlier_errors_2):.2f} px")
        
        # Save problem with both pose formats
        save_problem_with_both_formats(
            problem_file=problem_file,
            poses_axis_angle=poses_axis_angle,
            poses_forward_up=poses_forward_up,
            ground_correspondences=augmented_ground_corrs,
            image_correspondences=augmented_img_corrs,
            metadata=metadata,
            ground_truth_poses_axis_angle=ground_truth_poses_axis_angle,
            ground_truth_poses_forward_up=ground_truth_poses_forward_up,
            image_paths=image_paths,
            overlapping_pairs=overlapping_pairs,
            optimization_history=optimization_history,
            optimization_result=optimization_result,
            coordinate_system=coordinate_system,
            masked_ground_correspondence_images=masked_gcp_images,
            verbose=True
        )
    
    # Generate per-camera detailed results (before visualization)
    if save_per_camera_results and ground_truth_poses is not None:
        print(f"\n" + "="*60)
        print("GENERATING PER-CAMERA DETAILED RESULTS")
        print("="*60)
        
        output_dir = problem_file.replace('.json', '_camera_results')
        generate_per_camera_results(
            ground_truth_poses, recovered_poses,
            ground_corrs, img_corrs,
            fx, fy, cx, cy,
            IMAGE_WIDTH, IMAGE_HEIGHT,
            output_dir=output_dir
        )
    elif save_per_camera_results and ground_truth_poses is None:
        print(f"\n[INFO] Skipping per-camera detailed results (ground truth not available)")
    
    # Visualization (after results are saved)
    if show_visualization:
        print(f"\n" + "="*60)
        print("GENERATING VISUALIZATION")
        print("="*60)
        
        fig, ax = plt.subplots(figsize=(18, 10))
        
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
                    # FIX: rot is camera-to-world, so to transform direction: dir_world = rot @ dir_cam
                    ray_world = rot @ ray_cam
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
        
        # Debug: Check position differences
        print(f"\nPosition Comparison:")
        if ground_truth_poses is not None:
            print(f"Ground truth positions (first 2): {ground_truth_poses[:2, :2].cpu().numpy()}")
        print(f"Recovered positions (first 2): {recovered_poses[:2, :2].cpu().numpy()}")
        print(f"Nominal positions (first 2): {nominal_poses[:2, :2].cpu().numpy()}")
        
        # Plot footprints and positions
        if ground_truth_poses is not None:
            plot_footprints(ground_truth_poses, 'blue', 'Ground Truth Footprint', linestyle='-', linewidth=1.5, alpha=0.5, zorder=1)
            plot_positions(ground_truth_poses, 'blue', 'Ground Truth Positions', marker='o', zorder=3)
        
        plot_footprints(recovered_poses, 'green', 'Recovered Camera Footprint', linestyle='-', linewidth=1.5, alpha=0.5, zorder=2)
        # Make recovered positions more visible with larger size and white edge
        def plot_recovered_positions(poses, color, label, marker='o', zorder=1):
            xs = poses[:, 0].cpu().numpy()
            ys = poses[:, 1].cpu().numpy()
            ax.scatter(xs, ys, c=color, label=label, s=100, marker=marker, edgecolors='white', linewidths=2, zorder=zorder)
        plot_recovered_positions(recovered_poses, 'green', 'Recovered Camera Positions', marker='o', zorder=4)
        plot_footprints(nominal_poses, '#FF8800', 'Nominal/Initial Camera Footprint', linestyle='--', linewidth=3, alpha=1.0, zorder=10)
        plot_positions(nominal_poses, '#FF8800', 'Nominal/Initial Positions', marker='s', zorder=11)
        
        # Plot correspondences
        if len(ground_corrs) > 0:
            ground_points = np.array([c['world_point'] for c in ground_corrs])
            ax.scatter(ground_points[:, 0], ground_points[:, 1], c='red', label='Ground Correspondences', s=30, marker='x')
        
        ax.set_xlabel('Easting (m)')
        ax.set_ylabel('Northing (m)')
        ax.set_title(f'Camera Pose Optimization: {metadata["problem_name"]}')
        ax.legend()
        ax.axis('equal')
        plt.tight_layout()
        plt.show()
    
    return {
        "ground_truth_poses": ground_truth_poses,
        "nominal_poses": nominal_poses,
        "recovered_poses": recovered_poses,
        "losses": final_losses,
        "ground_truth_losses": (true_total, true_pos, true_ori, true_ground, true_img, true_cv) if ground_truth_poses is not None else None,
        "footprint_areas": (true_area, nominal_area, recovered_area),
        "position_errors": (nominal_errors, recovered_errors) if ground_truth_poses is not None else None
    }

if __name__ == "__main__":
    # Example usage - now saves both formats by default
    print("Running optimization with both pose formats (axis-angle + forward/up vectors)...")
    solve_problem(
        problem_file="viewer-vite/viewer/public/last_transect_problem2.json",
        optimiser_type='adam',
        pose_position_weight=0.0,
        img_corr_batch_size=20,
        lr=1,
        min_lr=1e-6,
        pose_orientation_weight=0.0,
        terrain_consistency_weight=1,
        ground_corr_weight=1.0,
        img_corr_weight=1e5,
        constant_velocity_weight=1e3,
        max_iters=5000,
        show_visualization=True,
        save_results=True
    ) 