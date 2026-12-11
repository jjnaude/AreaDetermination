import os
import torch
import torch.nn as nn
import torch.optim as optim
from torch import Tensor
from typing import List, Dict, Tuple
from dotenv import load_dotenv
import math
import numpy as np

# Load camera intrinsics from .env
load_dotenv()

FOCAL_LENGTH = float(os.getenv('FOCAL_LENGTH'))
SENSOR_WIDTH = float(os.getenv('SENSOR_WIDTH_MM'))
SENSOR_HEIGHT = float(os.getenv('SENSOR_HEIGHT_MM'))
IMAGE_WIDTH = int(os.getenv('IMAGE_WIDTH'))
IMAGE_HEIGHT = int(os.getenv('IMAGE_HEIGHT'))
PRINCIPAL_POINT_X = float(os.getenv('PRINCIPAL_POINT_X'))
PRINCIPAL_POINT_Y = float(os.getenv('PRINCIPAL_POINT_Y'))

# Device selection
DEVICE = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
print(f"[INFO] Using device: {DEVICE}")

# Helper: axis-angle to rotation matrix
# (batch version)
def axis_angle_to_matrix(axis_angle: Tensor) -> Tensor:
    # DO NOT call .to(DEVICE) here - it breaks gradients!
    # axis_angle: [N, 3]
    angle = torch.norm(axis_angle, dim=-1, keepdim=True)  # [N, 1]
    axis = axis_angle / (angle + 1e-8)
    ca = torch.cos(angle)
    sa = torch.sin(angle)
    C = 1 - ca
    x, y, z = axis[..., 0:1], axis[..., 1:2], axis[..., 2:3]
    xs, ys, zs = x * sa, y * sa, z * sa
    xC, yC, zC = x * C, y * C, z * C
    xyC, yzC, zxC = x * yC, y * zC, z * xC
    zeros = torch.zeros_like(x)
    ones = torch.ones_like(x)
    # Rodrigues' formula
    rot = torch.stack([
        ca + x * xC, xyC - zs, zxC + ys,
        xyC + zs, ca + y * yC, yzC - xs,
        zxC - ys, yzC + xs, ca + z * zC
    ], dim=-1).reshape(-1, 3, 3)
    return rot

# Helper: project 3D point to 2D pixel (batch version)
def project_point(
    point3d: Tensor,  # [B, 3]
    cam_pos: Tensor,  # [3]
    cam_rot: Tensor,  # [3, 3]
    fx, fy, cx, cy  # Can be float or Tensor
) -> Tensor:
    # DO NOT call .to(DEVICE) here - it breaks gradients!
    # All tensors should already be on the correct device
    # Transform world point to camera coordinates
    rel = point3d - cam_pos  # [B, 3]
    cam = rel @ cam_rot  # [B, 3]  - FIXED: correct transformation
    # OLD (WRONG): cam = (cam_rot @ rel.T).T
    x, y, z = cam[:, 0], cam[:, 1], cam[:, 2]
    u = fx * (x / z) + cx
    v = fy * (y / z) + cy
    return torch.stack([u, v], dim=-1)  # [B, 2]

# Helper: get camera intrinsics in pixels
def get_intrinsics():
    fx = FOCAL_LENGTH * IMAGE_WIDTH / SENSOR_WIDTH
    fy = FOCAL_LENGTH * IMAGE_HEIGHT / SENSOR_HEIGHT
    cx = PRINCIPAL_POINT_X
    cy = PRINCIPAL_POINT_Y
    return fx, fy, cx, cy

# Loss: pose prior (split)
def pose_position_loss(poses: Tensor, init_poses: Tensor) -> Tensor:
    # DO NOT call .to(DEVICE) here - it breaks gradients!
    return torch.sum((poses[:, :3] - init_poses[:, :3]) ** 2)

def pose_orientation_loss(poses: Tensor, init_poses: Tensor) -> Tensor:
    # DO NOT call .to(DEVICE) here - it breaks gradients!
    return torch.sum((poses[:, 3:6] - init_poses[:, 3:6]) ** 2)

# Pre-computed camera intrinsics as tensors (moved to GPU once)
CAMERA_INTRINSICS = None

def get_camera_intrinsics_tensors():
    global CAMERA_INTRINSICS
    if CAMERA_INTRINSICS is None:
        fx, fy, cx, cy = get_intrinsics()
        CAMERA_INTRINSICS = {
            'fx': torch.tensor(fx, device=DEVICE),
            'fy': torch.tensor(fy, device=DEVICE),
            'cx': torch.tensor(cx, device=DEVICE),
            'cy': torch.tensor(cy, device=DEVICE)
        }
    return CAMERA_INTRINSICS

# Pre-process ground correspondences into tensors
def preprocess_ground_correspondences(ground_corrs: List[Dict]) -> Dict:
    if not ground_corrs:
        return {'world_points': torch.empty(0, 3, device=DEVICE),
                'pixels': torch.empty(0, 2, device=DEVICE),
                'camera_indices': torch.empty(0, dtype=torch.long, device=DEVICE)}
    
    # Group by camera index for batch processing
    camera_groups = {}
    for i, corr in enumerate(ground_corrs):
        cam_idx = corr['image_index']
        if cam_idx not in camera_groups:
            camera_groups[cam_idx] = []
        camera_groups[cam_idx].append(i)
    
    # Create tensors
    world_points = torch.tensor([corr['world_point'] for corr in ground_corrs], device=DEVICE)
    pixels = torch.tensor([corr['pixel'] for corr in ground_corrs], device=DEVICE)
    camera_indices = torch.tensor([corr['image_index'] for corr in ground_corrs], dtype=torch.long, device=DEVICE)
    
    return {
        'world_points': world_points,
        'pixels': pixels, 
        'camera_indices': camera_indices,
        'camera_groups': camera_groups
    }

# Pre-process image correspondences into tensors
def preprocess_image_correspondences(img_corrs: List[Dict]) -> Dict:
    if not img_corrs:
        return {'pixels1': torch.empty(0, 2, device=DEVICE),
                'pixels2': torch.empty(0, 2, device=DEVICE),
                'camera_indices1': torch.empty(0, dtype=torch.long, device=DEVICE),
                'camera_indices2': torch.empty(0, dtype=torch.long, device=DEVICE)}
    
    # Create tensors
    pixels1 = torch.tensor([corr['pixel1'] for corr in img_corrs], device=DEVICE)
    pixels2 = torch.tensor([corr['pixel2'] for corr in img_corrs], device=DEVICE)
    camera_indices1 = torch.tensor([corr['image_index1'] for corr in img_corrs], dtype=torch.long, device=DEVICE)
    camera_indices2 = torch.tensor([corr['image_index2'] for corr in img_corrs], dtype=torch.long, device=DEVICE)
    
    return {
        'pixels1': pixels1,
        'pixels2': pixels2,
        'camera_indices1': camera_indices1,
        'camera_indices2': camera_indices2
    }

# Loss: ground correspondence (reprojection error)
def ground_correspondence_loss(
    poses: Tensor,  # [N, 6]
    ground_corrs: List[Dict],
) -> Tensor:
    # DO NOT call .to(DEVICE) here - it breaks gradients!
    fx, fy, cx, cy = get_intrinsics()
    loss = torch.tensor(0.0, device=DEVICE)
    for corr in ground_corrs:
        idx = corr['image_index']
        world_pt = torch.tensor(corr['world_point'], dtype=poses.dtype, device=poses.device).unsqueeze(0)  # [1, 3]
        pixel = torch.tensor(corr['pixel'], dtype=poses.dtype, device=poses.device)
        pos = poses[idx, :3]
        rot = axis_angle_to_matrix(poses[idx, 3:6].unsqueeze(0))[0]
        proj = project_point(world_pt, pos, rot, fx, fy, cx, cy)[0]
        loss = loss + torch.sum((proj - pixel) ** 2)
    return loss

# Loss: image correspondence coplanarity
def image_coplanarity_loss(
    poses: Tensor,  # [N, 6]
    img_corrs: List[Dict],
) -> Tensor:
    # DO NOT call .to(DEVICE) here - it breaks gradients!
    # NOTE: This is the non-optimized version, kept for reference.
    # The optimized version includes robust outlier rejection.
    fx, fy, cx, cy = get_intrinsics()
    
    # Collect all triple products first for robust estimation
    triple_products_list = []
    
    for corr in img_corrs:
        idx1 = corr['image_index1']
        idx2 = corr['image_index2']
        pixel1 = torch.tensor(corr['pixel1'], dtype=poses.dtype, device=poses.device)
        pixel2 = torch.tensor(corr['pixel2'], dtype=poses.dtype, device=poses.device)
        pos1 = poses[idx1, :3]
        rot1 = axis_angle_to_matrix(poses[idx1, 3:6].unsqueeze(0))[0]
        pos2 = poses[idx2, :3]
        rot2 = axis_angle_to_matrix(poses[idx2, 3:6].unsqueeze(0))[0]
        # Backproject pixel to ray in camera frame
        x1 = (pixel1[0] - cx) / fx
        y1 = (pixel1[1] - cy) / fy
        ray1_cam = torch.stack([x1, y1, torch.tensor(1.0, device=poses.device)])
        # rot1 is R_cam_to_world, so to transform direction: dir_world = R_cam_to_world @ dir_cam
        ray1_world = rot1 @ ray1_cam
        x2 = (pixel2[0] - cx) / fx
        y2 = (pixel2[1] - cy) / fy
        ray2_cam = torch.stack([x2, y2, torch.tensor(1.0, device=poses.device)])
        # rot2 is R_cam_to_world, so to transform direction: dir_world = R_cam_to_world @ dir_cam
        ray2_world = rot2 @ ray2_cam
        # Direction from cam1 to cam2
        dir12 = pos2 - pos1
        dir12 = dir12 / (torch.norm(dir12) + 1e-8)
        # Coplanarity: scalar triple product should be zero
        triple = torch.dot(ray1_world, torch.cross(ray2_world, dir12))
        triple_products_list.append(triple)
    
    if len(triple_products_list) == 0:
        return torch.tensor(0.0, device=poses.device)
    
    # Robust loss: exclude worst 10% of correspondences per image pair (outliers)
    if len(triple_products_list) > 10:
        # Group by image pair
        pair_groups = {}
        for idx, corr in enumerate(img_corrs):
            pair_key = (min(corr['image_index1'], corr['image_index2']), 
                       max(corr['image_index1'], corr['image_index2']))
            if pair_key not in pair_groups:
                pair_groups[pair_key] = []
            pair_groups[pair_key].append(idx)
        
        triple_products = torch.stack(triple_products_list)
        abs_triple_products = torch.abs(triple_products)
        
        # Apply per-pair outlier rejection
        inlier_mask = torch.zeros(len(triple_products), dtype=torch.bool, device=poses.device)
        for pair_key, indices in pair_groups.items():
            if len(indices) >= 2:
                indices_tensor = torch.tensor(indices, device=poses.device, dtype=torch.long)
                pair_abs_triple = abs_triple_products[indices_tensor]
                pair_num_inliers = max(1, int(0.9 * len(indices)))
                threshold_value, _ = torch.kthvalue(pair_abs_triple, pair_num_inliers)
                pair_inlier_mask = pair_abs_triple <= threshold_value
                for i, idx in enumerate(indices):
                    inlier_mask[idx] = pair_inlier_mask[i]
            else:
                for idx in indices:
                    inlier_mask[idx] = True
        
        inlier_triple_products = triple_products[inlier_mask]
        loss = torch.sum(inlier_triple_products ** 2)
        num_inliers_actual = torch.sum(inlier_mask).item()
        return loss / num_inliers_actual if num_inliers_actual > 0 else loss
    else:
        # Not enough correspondences for robust estimation
        loss = torch.tensor(0.0, device=poses.device)
        for triple in triple_products_list:
            loss = loss + triple ** 2
        return loss

class CameraPoseOptimiser:
    def __init__(self,
                 init_poses: Tensor,  # [N, 6]
                 ground_corrs: List[Dict],
                 img_corrs: List[Dict],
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
                 masked_gcp_images: List[int] = None,
                 device: torch.device = DEVICE,
                 use_warmup: bool = True,
                 warmup_iters: int = 10,
                 warmup_start_lr: float = 1e-6,
                 use_backtracking: bool = True,
                 backtrack_threshold: float = 1.1,
                 backtrack_lr_factor: float = 0.5):
        self.device = device
        
        # Store the position origin to work around float32 precision limits
        # For UTM coordinates (~500,000 m), float32 can't represent millimeter changes
        # So we subtract the mean and optimize relative positions
        self.position_origin = init_poses[:, :3].mean(dim=0).clone().detach().to(self.device)
        print(f"[INFO] Position origin for optimization: {self.position_origin.cpu().numpy()}")
        print(f"[INFO] This avoids float32 precision issues with large UTM coordinates")
        
        # Convert to relative positions
        init_poses_relative = init_poses.clone().to(self.device)
        init_poses_relative[:, :3] -= self.position_origin
        
        # Scale parameters to have similar magnitudes for better optimization
        # Position errors are ~meters, orientation errors are ~0.01-0.1 radians
        # Scale positions down and orientations up to make them comparable
        self.position_scale = 10.0  # Divide positions by 10 (meters → decameters)
        self.orientation_scale = 10.0  # Multiply orientations by 10 (radians → deciradians)
        
        init_poses_scaled = init_poses_relative.clone()
        init_poses_scaled[:, :3] /= self.position_scale
        init_poses_scaled[:, 3:6] *= self.orientation_scale
        
        print(f"[INFO] Parameter scaling: positions ÷{self.position_scale}, orientations ×{self.orientation_scale}")
        print(f"[INFO] This balances parameter magnitudes for better optimization")
        
        self.init_poses = init_poses_scaled.clone().detach()
        self.poses = nn.Parameter(init_poses_scaled.clone().detach())
        self.ground_corrs = ground_corrs
        self.img_corrs = img_corrs
        self.masked_gcp_images = set(masked_gcp_images) if masked_gcp_images else set()
        
        # Filter ground correspondences to exclude masked images
        # Keep all correspondences for error metric calculation, but only use non-masked for loss
        if self.masked_gcp_images:
            self.active_ground_corrs = [corr for corr in ground_corrs if corr['image_index'] not in self.masked_gcp_images]
            num_masked = len(ground_corrs) - len(self.active_ground_corrs)
            print(f"[INFO] Masking {num_masked} ground correspondences from images {sorted(self.masked_gcp_images)}")
            print(f"[INFO] Using {len(self.active_ground_corrs)} ground correspondences for optimization")
        else:
            self.active_ground_corrs = ground_corrs
        
        # Pre-compute camera intrinsics and correspondence data
        self.camera_intrinsics = get_camera_intrinsics_tensors()
        
        # Convert ground correspondences to relative coordinates (only for active ones used in optimization)
        active_ground_corrs_relative = []
        for corr in self.active_ground_corrs:
            corr_rel = corr.copy()
            world_pt = torch.tensor(corr['world_point'], dtype=torch.float32, device=self.device)
            world_pt_rel = world_pt - self.position_origin
            corr_rel['world_point'] = world_pt_rel.cpu().numpy().tolist()
            active_ground_corrs_relative.append(corr_rel)
        
        self.ground_data = preprocess_ground_correspondences(active_ground_corrs_relative)
        self.img_data = preprocess_image_correspondences(img_corrs)
        
        # Static sampling of image correspondences for optimization
        # This avoids the instability caused by different random samples each iteration
        # Sample per image pair to ensure good coverage across all camera relationships
        self.static_batch_indices = None
        if img_corr_batch_size is not None and img_corr_batch_size < len(img_corrs):
            # Group correspondences by image pair
            pair_groups = {}
            for i, corr in enumerate(img_corrs):
                pair_key = (min(corr['image_index1'], corr['image_index2']), 
                           max(corr['image_index1'], corr['image_index2']))
                if pair_key not in pair_groups:
                    pair_groups[pair_key] = []
                pair_groups[pair_key].append(i)
            
            # Sample from each pair
            sampled_indices = []
            total_sampled = 0
            for pair_key, indices in pair_groups.items():
                # Sample up to img_corr_batch_size from this pair
                pair_sample_size = min(img_corr_batch_size, len(indices))
                if pair_sample_size > 0:
                    # Randomly sample from this pair
                    pair_indices = torch.tensor(indices, device=self.device)
                    if len(indices) <= img_corr_batch_size:
                        # Use all correspondences for this pair
                        sampled_indices.extend(indices)
                    else:
                        # Randomly sample from this pair
                        pair_sample = torch.randperm(len(indices), device=self.device)[:pair_sample_size]
                        sampled_indices.extend(pair_indices[pair_sample].cpu().numpy().tolist())
                    total_sampled += pair_sample_size
            
            self.static_batch_indices = torch.tensor(sampled_indices, device=self.device)
            print(f"[INFO] Per-pair static sampling: using {total_sampled}/{len(img_corrs)} correspondences across {len(pair_groups)} image pairs")
            print(f"[INFO]   Target: {img_corr_batch_size} per pair, actual: {total_sampled/len(pair_groups):.1f} average per pair")
        
        self.optimiser_type = optimiser_type
        self.lr = lr
        self.pose_position_weight = pose_position_weight
        self.pose_orientation_weight = pose_orientation_weight
        self.ground_corr_weight = ground_corr_weight
        self.img_corr_weight = img_corr_weight
        self.constant_velocity_weight = constant_velocity_weight
        self.terrain_consistency_weight = terrain_consistency_weight
        self.img_corr_batch_size = img_corr_batch_size
        self.max_iters = max_iters
        self.min_lr = min_lr
        
        # Track inlier mask for image correspondences (for diagnostic output)
        # This will only contain inliers for the sampled subset
        self.img_corr_inlier_mask = None
        self.sampled_img_corr_indices = None  # Original indices of sampled correspondences
        self.best_losses_tuple = None  # Best loss values for recovery on interruption
        
        # Warmup and backtracking parameters
        self.use_warmup = use_warmup
        self.warmup_iters = warmup_iters
        self.warmup_start_lr = warmup_start_lr
        self.use_backtracking = use_backtracking
        self.backtrack_threshold = backtrack_threshold
        self.backtrack_lr_factor = backtrack_lr_factor

    def unscale_poses(self, poses_scaled: Tensor) -> Tensor:
        """Convert scaled poses back to real units for loss computation"""
        poses_unscaled = poses_scaled.clone()
        poses_unscaled[:, :3] *= self.position_scale  # Decameters → meters
        poses_unscaled[:, 3:6] /= self.orientation_scale  # Deciradians → radians
        return poses_unscaled
    
    def compute_rotation_matrices(self, poses_scaled: Tensor) -> Tensor:
        """Pre-compute rotation matrices for all cameras
        Note: Must unscale orientations before computing rotation matrices"""
        poses_unscaled = self.unscale_poses(poses_scaled)
        return axis_angle_to_matrix(poses_unscaled[:, 3:6])  # [N, 3, 3]

    def ground_correspondence_loss_optimized(self, poses_scaled: Tensor, rotation_matrices: Tensor) -> Tensor:
        """Optimized ground correspondence loss using batch operations
        Note: rotation_matrices are already unscaled, but we need to unscale positions
        Only uses active (non-masked) ground correspondences"""
        if len(self.active_ground_corrs) == 0:
            return torch.tensor(0.0, device=self.device)
        
        fx = self.camera_intrinsics['fx']
        fy = self.camera_intrinsics['fy']
        cx = self.camera_intrinsics['cx']
        cy = self.camera_intrinsics['cy']
        
        # Unscale positions for projection
        poses_unscaled = self.unscale_poses(poses_scaled)
        
        # Accumulate losses in a list to avoid breaking computational graph
        loss_terms = []
        
        # Process each camera's ground correspondences in batches
        for cam_idx, corr_indices in self.ground_data['camera_groups'].items():
            if len(corr_indices) == 0:
                continue
                
            # Get all world points and pixels for this camera
            world_pts = self.ground_data['world_points'][corr_indices]  # [num_corrs, 3]
            target_pixels = self.ground_data['pixels'][corr_indices]    # [num_corrs, 2]
            
            # Get camera pose and rotation (unscaled for projection)
            cam_pos = poses_unscaled[cam_idx, :3]  # [3]
            cam_rot = rotation_matrices[cam_idx]  # [3, 3]
            
            # Batch project all points for this camera
            projected_pixels = project_point(world_pts, cam_pos, cam_rot, fx, fy, cx, cy)  # [num_corrs, 2]
            
            # Compute reprojection errors
            errors = projected_pixels - target_pixels  # [num_corrs, 2]
            squared_errors = torch.sum(errors ** 2, dim=1)  # [num_corrs]
            
            loss_terms.append(torch.sum(squared_errors))
        
        total_loss = sum(loss_terms) if loss_terms else torch.tensor(0.0, device=self.device)
        # Normalize by number of ACTIVE correspondences to keep gradients reasonable
        return total_loss / len(self.active_ground_corrs) if len(self.active_ground_corrs) > 0 else total_loss

    def image_coplanarity_loss_optimized(self, poses_scaled: Tensor, rotation_matrices: Tensor) -> Tuple[Tensor, Tensor]:
        """Optimized image coplanarity loss and terrain consistency loss using batch operations.
        
        Computes both losses together to share computation of rays, inliers, and triangulated points.
        Uses stochastic batching to sample a subset of correspondences on each iteration for speed.
        
        Returns:
            Tuple of (coplanarity_loss, terrain_consistency_loss)
        Note: rotation_matrices are already unscaled, but we need to unscale positions"""
        if len(self.img_corrs) == 0:
            return torch.tensor(0.0, device=self.device), torch.tensor(0.0, device=self.device)
        
        fx = self.camera_intrinsics['fx']
        fy = self.camera_intrinsics['fy']
        cx = self.camera_intrinsics['cx']
        cy = self.camera_intrinsics['cy']
        
        # Unscale positions for coplanarity computation
        poses_unscaled = self.unscale_poses(poses_scaled)
        
        # Static batching: use pre-sampled subset of correspondences
        if self.static_batch_indices is not None:
            # Use the static batch sampled at initialization
            pixels1 = self.img_data['pixels1'][self.static_batch_indices]  # [batch_size, 2]
            pixels2 = self.img_data['pixels2'][self.static_batch_indices]  # [batch_size, 2]
            cam_indices1 = self.img_data['camera_indices1'][self.static_batch_indices]  # [batch_size]
            cam_indices2 = self.img_data['camera_indices2'][self.static_batch_indices]  # [batch_size]
            # Store original indices for result tracking
            self.sampled_img_corr_indices = self.static_batch_indices.cpu().numpy()
        else:
            # Use all correspondences
            pixels1 = self.img_data['pixels1']  # [num_corrs, 2]
            pixels2 = self.img_data['pixels2']  # [num_corrs, 2]
            cam_indices1 = self.img_data['camera_indices1']  # [num_corrs]
            cam_indices2 = self.img_data['camera_indices2']  # [num_corrs]
            # All correspondences are sampled
            self.sampled_img_corr_indices = np.arange(len(self.img_corrs))
        
        # Get camera positions and rotations for all correspondences (unscaled)
        pos1 = poses_unscaled[cam_indices1, :3]  # [num_corrs, 3]
        pos2 = poses_unscaled[cam_indices2, :3]  # [num_corrs, 3]
        rot1 = rotation_matrices[cam_indices1]  # [num_corrs, 3, 3]
        rot2 = rotation_matrices[cam_indices2]  # [num_corrs, 3, 3]
        
        # Backproject pixels to rays in camera frame (batch operation)
        x1 = (pixels1[:, 0] - cx) / fx  # [num_corrs]
        y1 = (pixels1[:, 1] - cy) / fy  # [num_corrs]
        ray1_cam = torch.stack([x1, y1, torch.ones_like(x1)], dim=1)  # [num_corrs, 3]
        #ray1_cam = ray1_cam / torch.norm(ray1_cam, dim=1, keepdim=True)  # [num_corrs, 3]
        
        x2 = (pixels2[:, 0] - cx) / fx  # [num_corrs]
        y2 = (pixels2[:, 1] - cy) / fy  # [num_corrs]
        ray2_cam = torch.stack([x2, y2, torch.ones_like(x2)], dim=1)  # [num_corrs, 3]
        #ray2_cam = ray2_cam / torch.norm(ray2_cam, dim=1, keepdim=True)  # [num_corrs, 3]
        
        # Transform rays to world coordinates (batch operation)
        # rot1 and rot2 are R_cam_to_world, so to transform direction: dir_world = R_cam_to_world @ dir_cam
        ray1_world = torch.bmm(rot1, ray1_cam.unsqueeze(2)).squeeze(2)  # [num_corrs, 3]
        ray2_world = torch.bmm(rot2, ray2_cam.unsqueeze(2)).squeeze(2)  # [num_corrs, 3]
        
        # Direction from cam1 to cam2 (batch operation)
        dir12 = pos2 - pos1  # [num_corrs, 3]
        #dir12 = dir12 / (torch.norm(dir12, dim=1, keepdim=True) + 1e-8)  # [num_corrs, 3]
        
        # Compute coplanarity: scalar triple product (batch operation)
        cross_product = torch.cross(ray2_world, dir12, dim=1)  # [num_corrs, 3]
        triple_products = torch.sum(ray1_world * cross_product, dim=1)  # [num_corrs]
        
        # Robust loss: exclude worst 10% of correspondences per image pair (outliers)
        # This makes optimization immune to outliers as long as <10% are bad within each pair
        num_batch_corrs = len(triple_products)
        if num_batch_corrs > 10:  # Only apply if we have enough correspondences in batch
            # Group correspondences by image pair for per-pair outlier rejection
            pair_groups = {}
            for idx in range(len(cam_indices1)):
                pair_key = (int(cam_indices1[idx].item()), int(cam_indices2[idx].item()))
                # Normalize pair key (lower index first)
                pair_key = (min(pair_key), max(pair_key))
                if pair_key not in pair_groups:
                    pair_groups[pair_key] = []
                pair_groups[pair_key].append(idx)
            
            # Apply outlier rejection per pair
            inlier_mask = torch.zeros(len(triple_products), dtype=torch.bool, device=self.device)
            abs_triple_products = torch.abs(triple_products)
            
            total_pairs = 0
            total_inliers_count = 0
            total_outliers_count = 0
            
            for pair_key, indices in pair_groups.items():
                if len(indices) >= 2:  # Need at least 2 correspondences to do outlier rejection
                    indices_tensor = torch.tensor(indices, device=self.device, dtype=torch.long)
                    pair_abs_triple = abs_triple_products[indices_tensor]
                    
                    # Find 90th percentile threshold for this pair
                    pair_num_inliers = max(1, int(0.9 * len(indices)))  # At least 1 inlier
                    if len(indices) > 1:
                        threshold_value, _ = torch.kthvalue(pair_abs_triple, pair_num_inliers)
                        pair_inlier_mask = pair_abs_triple <= threshold_value
                    else:
                        # Single correspondence, always an inlier
                        pair_inlier_mask = torch.ones(1, dtype=torch.bool, device=self.device)
                    
                    # Update global inlier mask
                    for i, idx in enumerate(indices):
                        inlier_mask[idx] = pair_inlier_mask[i]
                    
                    total_inliers_count += torch.sum(pair_inlier_mask).item()
                    total_outliers_count += len(indices) - torch.sum(pair_inlier_mask).item()
                    total_pairs += 1
                else:
                    # Single correspondence, always an inlier
                    for idx in indices:
                        inlier_mask[idx] = True
                    total_inliers_count += len(indices)
                    total_pairs += 1
            
            # Only use inliers for loss computation
            inlier_triple_products = triple_products[inlier_mask]
            
            # Sum squared coplanarity errors (only for inliers)
            total_loss = torch.sum(inlier_triple_products ** 2)
            
            # Store inlier mask for diagnostic output (convert to CPU numpy for later use)
            self.img_corr_inlier_mask = inlier_mask.cpu().numpy()
            
            # Store outlier info for debugging
            if not hasattr(self, '_outlier_info_printed'):
                self._outlier_info_printed = True
                print(f"[INFO] Per-pair robust loss: {total_inliers_count}/{len(triple_products)} inliers across {total_pairs} pairs, excluding {total_outliers_count} outliers")
                print(f"[INFO]   Average: {total_inliers_count/total_pairs:.1f} inliers per pair, {total_outliers_count/total_pairs:.1f} outliers per pair")
            
            # Compute terrain consistency loss using inliers only
            terrain_loss = self._compute_terrain_consistency_loss(
                pos1, pos2, ray1_world, ray2_world, cam_indices1, cam_indices2, inlier_mask
            )
            
            # Normalize by number of inliers
            coplanarity_loss = total_loss / total_inliers_count if total_inliers_count > 0 else total_loss
            return coplanarity_loss, terrain_loss
        else:
            # Not enough correspondences in batch to do robust estimation
            total_loss = torch.sum(triple_products ** 2)
            coplanarity_loss = total_loss / num_batch_corrs if num_batch_corrs > 0 else total_loss
            # No terrain loss if we can't compute inliers
            terrain_loss = torch.tensor(0.0, device=self.device)
            return coplanarity_loss, terrain_loss

    def _compute_terrain_consistency_loss(self, pos1: Tensor, pos2: Tensor, 
                                           ray1_world: Tensor, ray2_world: Tensor,
                                           cam_indices1: Tensor, cam_indices2: Tensor,
                                           inlier_mask: Tensor) -> Tensor:
        """Compute terrain consistency loss from triangulated points.
        
        For each inlier correspondence, triangulates a 3D point. Groups these points
        by the images they appear in, and computes the standard deviation of z-coordinates
        for each image. Returns the sum of all standard deviations as the loss.
        
        Args:
            pos1, pos2: Camera positions [num_corrs, 3]
            ray1_world, ray2_world: Ray directions in world coordinates [num_corrs, 3]
            cam_indices1, cam_indices2: Camera indices [num_corrs]
            inlier_mask: Boolean mask indicating inliers [num_corrs]
        
        Returns:
            Terrain consistency loss (sum of std devs of z-coordinates per image)
        """
        # Filter to inliers only
        pos1_inliers = pos1[inlier_mask]  # [num_inliers, 3]
        pos2_inliers = pos2[inlier_mask]  # [num_inliers, 3]
        ray1_inliers = ray1_world[inlier_mask]  # [num_inliers, 3]
        ray2_inliers = ray2_world[inlier_mask]  # [num_inliers, 3]
        cam_idx1_inliers = cam_indices1[inlier_mask]  # [num_inliers]
        cam_idx2_inliers = cam_indices2[inlier_mask]  # [num_inliers]
        
        if len(pos1_inliers) == 0:
            return torch.tensor(0.0, device=self.device)
        
        # Normalize rays for triangulation
        ray1_inliers = ray1_inliers / (torch.norm(ray1_inliers, dim=1, keepdim=True) + 1e-8)
        ray2_inliers = ray2_inliers / (torch.norm(ray2_inliers, dim=1, keepdim=True) + 1e-8)
        
        # Triangulate 3D points using midpoint of closest approach
        # For two rays: P1 + t1*d1 and P2 + t2*d2
        # We find t1, t2 that minimize distance between the two points
        w = pos1_inliers - pos2_inliers  # [num_inliers, 3]
        a = torch.sum(ray1_inliers * ray1_inliers, dim=1)  # [num_inliers]
        b = torch.sum(ray1_inliers * ray2_inliers, dim=1)  # [num_inliers]
        c = torch.sum(ray2_inliers * ray2_inliers, dim=1)  # [num_inliers]
        d = torch.sum(ray1_inliers * w, dim=1)  # [num_inliers]
        e = torch.sum(ray2_inliers * w, dim=1)  # [num_inliers]
        
        denom = a * c - b * b + 1e-8  # [num_inliers]
        t1 = (b * e - c * d) / denom  # [num_inliers]
        t2 = (a * e - b * d) / denom  # [num_inliers]
        
        # Closest points on each ray
        closest1 = pos1_inliers + t1.unsqueeze(1) * ray1_inliers  # [num_inliers, 3]
        closest2 = pos2_inliers + t2.unsqueeze(1) * ray2_inliers  # [num_inliers, 3]
        
        # Midpoint (triangulated 3D point)
        triangulated_points = (closest1 + closest2) / 2.0  # [num_inliers, 3]
        
        # Extract z-coordinates (height)
        z_coords = triangulated_points[:, 2]  # [num_inliers]
        
        # Group by image index - each point appears in two images
        # Create a dictionary to accumulate z-coordinates for each image
        num_cameras = self.poses.shape[0]
        image_z_coords = {i: [] for i in range(num_cameras)}
        
        # Add z-coordinates to both images for each correspondence
        for idx, (cam_idx1, cam_idx2, z) in enumerate(zip(cam_idx1_inliers, cam_idx2_inliers, z_coords)):
            cam_idx1_int = int(cam_idx1.item())
            cam_idx2_int = int(cam_idx2.item())
            image_z_coords[cam_idx1_int].append(z)
            image_z_coords[cam_idx2_int].append(z)
        
        # Compute std dev for each image and sum them
        std_devs = []
        for cam_idx in range(num_cameras):
            z_list = image_z_coords[cam_idx]
            if len(z_list) >= 2:  # Need at least 2 points to compute std dev
                z_tensor = torch.stack(z_list)  # [num_points_for_this_image]
                std_dev = torch.std(z_tensor)
                std_devs.append(std_dev)
        
        if len(std_devs) == 0:
            return torch.tensor(0.0, device=self.device)
        
        # Sum all standard deviations
        total_std_dev = sum(std_devs)
        
        # Normalize by number of cameras with points to keep gradients reasonable
        return total_std_dev / len(std_devs)

    def constant_velocity_loss(self, poses_scaled: Tensor) -> Tensor:
        """Constant velocity prior loss
        
        For poses 1..N-1, compute the interpolated position as the average of 
        the previous and next pose positions. The loss is the sum of squared
        differences between actual and interpolated positions.
        
        This enforces that positions lie on a straight line (constant velocity).
        Works with scaled poses for consistency with other loss terms.
        """
        num_poses = poses_scaled.shape[0]
        if num_poses < 3:
            # Need at least 3 poses to compute this loss
            return torch.tensor(0.0, device=self.device)
        
        # Get positions for all poses (scaled)
        positions = poses_scaled[:, :3]  # [N, 3]
        
        # For poses 1 to N-1, compute interpolated positions
        prev_positions = positions[:-2]  # Poses 0 to N-2: [N-2, 3]
        next_positions = positions[2:]   # Poses 2 to N: [N-2, 3]
        interpolated_positions = (prev_positions + next_positions) / 2.0  # [N-2, 3]
        
        # Get actual positions for middle poses
        actual_positions = positions[1:-1]  # Poses 1 to N-1: [N-2, 3]
        
        # Compute squared differences
        errors = actual_positions - interpolated_positions  # [N-2, 3]
        squared_errors = torch.sum(errors ** 2, dim=1)  # [N-2]
        
        # Sum all errors
        total_loss = torch.sum(squared_errors)
        
        # Normalize by number of middle poses to keep gradients reasonable
        return total_loss / (num_poses - 2) if num_poses > 2 else total_loss

    def loss(self):
        # Pre-compute rotation matrices once for all loss functions
        rotation_matrices = self.compute_rotation_matrices(self.poses)
        
        l_pos = pose_position_loss(self.poses, self.init_poses)
        l_ori = pose_orientation_loss(self.poses, self.init_poses)
        l2 = self.ground_correspondence_loss_optimized(self.poses, rotation_matrices)
        l3, l_terrain = self.image_coplanarity_loss_optimized(self.poses, rotation_matrices)
        l_cv = self.constant_velocity_loss(self.poses)
        total = (self.pose_position_weight * l_pos +
                 self.pose_orientation_weight * l_ori +
                 self.ground_corr_weight * l2 +
                 self.img_corr_weight * l3 +
                 self.constant_velocity_weight * l_cv +
                 self.terrain_consistency_weight * l_terrain)
        return total, l_pos, l_ori, l2, l3, l_cv, l_terrain

    def optimise(self):
        params = [self.poses]
        last_losses = None
        if self.optimiser_type.lower() == 'adam':
            # Start with warmup LR if enabled, otherwise use target LR
            initial_lr = self.warmup_start_lr if self.use_warmup else self.lr
            optimiser = optim.Adam(params, lr=initial_lr)
            scheduler = optim.lr_scheduler.ReduceLROnPlateau(optimiser, mode='min', factor=0.5, patience=100)
            
            # Initialize checkpoint tracking
            best_loss = float('inf')
            best_poses = None
            self.best_losses_tuple = None
            consecutive_increases = 0
            
            # Warmup info
            if self.use_warmup:
                print(f"[INFO] Using learning rate warmup: {self.warmup_start_lr:.6e} → {self.lr:.6e} over {self.warmup_iters} iterations")
            if self.use_backtracking:
                print(f"[INFO] Using adaptive backtracking: will reject steps that increase loss by >{self.backtrack_threshold}x and reduce LR")
            
            # DEBUG: Check optimizer state and parameter setup
            print(f"[DEBUG] Optimizer created. Num param groups: {len(optimiser.param_groups)}")
            print(f"[DEBUG] Params in group 0: {len(optimiser.param_groups[0]['params'])}")
            print(f"[DEBUG] self.poses requires_grad: {self.poses.requires_grad}")
            print(f"[DEBUG] self.poses shape: {self.poses.shape}")
            print(f"[DEBUG] self.poses device: {self.poses.device}")
            print(f"[DEBUG] Initial camera 0 position (scaled): {self.poses[0, :3]}")
            unscaled_init = self.unscale_poses(self.poses)
            print(f"[DEBUG] Initial camera 0 position (unscaled, relative): {unscaled_init[0, :3]}")
            
            # Track position evolution
            initial_pos_cam0 = self.poses[0, :3].clone().detach()
            
            for i in range(self.max_iters):
                # Apply warmup schedule
                if self.use_warmup and i < self.warmup_iters:
                    # Linear warmup
                    warmup_factor = (i + 1) / self.warmup_iters
                    current_target_lr = self.warmup_start_lr + warmup_factor * (self.lr - self.warmup_start_lr)
                    for param_group in optimiser.param_groups:
                        param_group['lr'] = current_target_lr
                
                # Compute loss and gradients
                optimiser.zero_grad()
                total, l_pos, l_ori, l2, l3, l_cv, l_terrain = self.loss()
                
                # Update best checkpoint if this is the best loss so far
                current_loss = float(total)
                if current_loss < best_loss:
                    best_loss = current_loss
                    best_poses = self.poses.data.clone().detach()
                    self.best_losses_tuple = (float(total), float(l_pos), float(l_ori), float(l2), float(l3), float(l_cv), float(l_terrain))
                    consecutive_increases = 0
                
                # Backtracking: if loss increased significantly, reject the step
                if self.use_backtracking and i > 0 and current_loss > best_loss * self.backtrack_threshold:
                    consecutive_increases += 1
                    
                    # Restore previous poses
                    if best_poses is not None:
                        self.poses.data = best_poses.clone()
                        
                        # Reduce learning rate
                        current_lr = optimiser.param_groups[0]['lr']
                        new_lr = current_lr * self.backtrack_lr_factor
                        for param_group in optimiser.param_groups:
                            param_group['lr'] = new_lr
                        
                        if i % 10 == 0 or consecutive_increases == 1:
                            print(f"[BACKTRACK] Iter {i}: Loss increased to {current_loss:.6f} (best: {best_loss:.6f}). "
                                  f"Rejecting step and reducing LR: {current_lr:.6e} → {new_lr:.6e}")
                        
                        # Skip the rest of this iteration - don't take a step
                        continue
                
                total.backward()
                
                # Debug: Check gradients on first few iterations
                if i <= 2 and self.poses.grad is not None:
                    pos_grad_norm = torch.norm(self.poses.grad[:, :3]).item()
                    ori_grad_norm = torch.norm(self.poses.grad[:, 3:6]).item()
                    # Component-wise gradient norms
                    grad_x_norm = torch.norm(self.poses.grad[:, 0]).item()
                    grad_y_norm = torch.norm(self.poses.grad[:, 1]).item()
                    grad_z_norm = torch.norm(self.poses.grad[:, 2]).item()
                    print(f"[DEBUG] Iter {i} - Position gradient norm: {pos_grad_norm:.6e}, Orientation gradient norm: {ori_grad_norm:.6e}")
                    print(f"[DEBUG] Iter {i} - Position gradient components: X={grad_x_norm:.6e}, Y={grad_y_norm:.6e}, Z={grad_z_norm:.6e}")
                    print(f"[DEBUG] Iter {i} - Loss components: pos={float(l_pos):.4f} ori={float(l_ori):.4f} ground={float(l2):.4f} img={float(l3):.4f} cv={float(l_cv):.4f}")
                    if i == 0:
                        # Print a sample of actual gradient values for camera 0
                        print(f"[DEBUG] Camera 0 position gradients: X={self.poses.grad[0, 0]:.6e}, Y={self.poses.grad[0, 1]:.6e}, Z={self.poses.grad[0, 2]:.6e}")
                        print(f"[DEBUG] Camera 0 orientation gradients: {self.poses.grad[0, 3:6]}")
                    if pos_grad_norm < 1e-10:
                        print(f"[WARNING] Position gradients are near zero! Ground corr loss and image loss not producing position gradients.")
                
                # DEBUG: Check what's happening to X/Y on first step
                if i == 0:
                    pos_before_step = self.poses[0, :3].clone().detach()
                
                optimiser.step()
                
                # DEBUG: See actual update
                if i == 0:
                    pos_after_step = self.poses[0, :3].clone().detach()
                    print(f"[DEBUG] After optimizer.step():")
                    print(f"[DEBUG]   Position before: X={pos_before_step[0]:.6f}, Y={pos_before_step[1]:.6f}, Z={pos_before_step[2]:.6f}")
                    print(f"[DEBUG]   Position after:  X={pos_after_step[0]:.6f}, Y={pos_after_step[1]:.6f}, Z={pos_after_step[2]:.6f}")
                    print(f"[DEBUG]   Change: dX={pos_after_step[0]-pos_before_step[0]:.6e}, dY={pos_after_step[1]-pos_before_step[1]:.6e}, dZ={pos_after_step[2]-pos_before_step[2]:.6e}")
                    # Check Adam's state
                    if 'exp_avg' in optimiser.state[self.poses]:
                        exp_avg = optimiser.state[self.poses]['exp_avg'][0, :3]
                        print(f"[DEBUG]   Adam exp_avg (momentum): X={exp_avg[0]:.6e}, Y={exp_avg[1]:.6e}, Z={exp_avg[2]:.6e}")
                
                scheduler.step(total)  # Reduce lr when plateaued
                
                # Check for early termination based on minimum learning rate
                current_lr = optimiser.param_groups[0]['lr']
                if self.min_lr is not None and current_lr < self.min_lr:
                    print(f"\n[INFO] Early termination: Learning rate ({current_lr:.6e}) dropped below min_lr ({self.min_lr:.6e}) at iteration {i}")
                    last_losses = (float(total), float(l_pos), float(l_ori), float(l2), float(l3), float(l_cv))
                    break
                
                if i % 10 == 0:
                    # Track total displacement from initial position
                    pos_displacement = torch.norm(self.poses[0, :3] - initial_pos_cam0).item()
                    # Component-wise displacement
                    dx = (self.poses[0, 0] - initial_pos_cam0[0]).item()
                    dy = (self.poses[0, 1] - initial_pos_cam0[1]).item()
                    dz = (self.poses[0, 2] - initial_pos_cam0[2]).item()
                    warmup_tag = " [WARMUP]" if (self.use_warmup and i < self.warmup_iters) else ""
                    print(f"Iter {i}: LR: {current_lr:.6f} total={float(total):.6f} pos={float(l_pos):.4f} ori={float(l_ori):.4f} ground={float(l2):.4f} img={float(l3):.4f} cv={float(l_cv):.4f} terrain={float(l_terrain):.4f}{warmup_tag}")
                    #print(f"       Cam0 displacement: Total={pos_displacement:.4f}m  dX={dx:.4f}m  dY={dy:.4f}m  dZ={dz:.4f}m")
                last_losses = (float(total), float(l_pos), float(l_ori), float(l2), float(l3), float(l_cv), float(l_terrain))
            
            # Restore best checkpoint if it's better than the final iteration
            if best_poses is not None and best_loss < float(total):
                print(f"\n[INFO] Restoring best checkpoint from optimization (loss: {best_loss:.6f} vs final: {float(total):.6f})")
                self.poses.data = best_poses
                last_losses = self.best_losses_tuple
        elif self.optimiser_type.lower() == 'lbfgs':
            optimiser = optim.LBFGS(params, lr=0.1, max_iter=20, history_size=10, line_search_fn='strong_wolfe')
            def closure():
                optimiser.zero_grad()
                total, l_pos, l_ori, l2, l3, l_cv, l_terrain = self.loss()
                print(f"Iter : total={float(total):.6f} pos={float(l_pos):.4f} ori={float(l_ori):.4f} ground={float(l2):.4f} img={float(l3):.4f} cv={float(l_cv):.4f} terrain={float(l_terrain):.4f}")
                total.backward()
                #torch.nn.utils.clip_grad_norm_(params, max_norm=1)
                return total
            for step in range(self.max_iters // 20):  # LBFGS takes multiple line search steps per call
                optimiser.step(closure)
                # Check if converged or diverged
                #total, l_pos, l_ori, l2, l3, l_cv = self.loss()
                #if not torch.isfinite(total) or iteration[0] >= self.max_iters:
                #    break
            total, l_pos, l_ori, l2, l3, l_cv, l_terrain = self.loss()
            print(f"Final loss: total={total.item():.6f} pos={l_pos.item():.4f} ori={l_ori.item():.4f} ground={l2.item():.4f} img={l3.item():.4f} cv={l_cv.item():.4f} terrain={l_terrain.item():.4f}")
            last_losses = (float(total), float(l_pos), float(l_ori), float(l2), float(l3), float(l_cv), float(l_terrain))
        else:
            raise ValueError(f"Unknown optimiser type: {self.optimiser_type}")
        
        # Convert back to absolute coordinates
        # 1. Unscale parameters
        final_poses = self.unscale_poses(self.poses.detach())
        # 2. Add back position origin
        final_poses[:, :3] += self.position_origin
        
        return final_poses, last_losses, self.img_corr_inlier_mask

# Example usage stub (fill in your data)
if __name__ == "__main__":
    # Example: N cameras
    N = 3
    init_poses = torch.zeros((N, 6), dtype=torch.float32)  # Replace with your initial guesses
    ground_corrs = [
        # Example: {"world_point": [x, y, z], "image_index": 0, "pixel": [u, v]}
    ]
    img_corrs = [
        # Example: {"image_index1": 0, "pixel1": [u, v], "image_index2": 1, "pixel2": [u, v]}
    ]
    optimiser = CameraPoseOptimiser(
        init_poses=init_poses,
        ground_corrs=ground_corrs,
        img_corrs=img_corrs,
        optimiser_type='adam',  # or 'lbfgs'
        lr=1e-1,
        pose_position_weight=0.0,
        pose_orientation_weight=0.0,
        ground_corr_weight=1.0,
        img_corr_weight=1.0,
        max_iters=1000
    )
    final_poses, final_losses = optimiser.optimise()
    print("Final poses:", final_poses)
    print("Final losses:", final_losses) 