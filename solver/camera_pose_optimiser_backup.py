import os
import torch
import torch.nn as nn
import torch.optim as optim
from torch import Tensor
from typing import List, Dict, Tuple
from dotenv import load_dotenv
import math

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
    cam = (cam_rot @ rel.T).T  # [B, 3]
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
    fx, fy, cx, cy = get_intrinsics()
    loss = torch.tensor(0.0, device=poses.device)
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
        ray1_world = rot1.T @ ray1_cam
        x2 = (pixel2[0] - cx) / fx
        y2 = (pixel2[1] - cy) / fy
        ray2_cam = torch.stack([x2, y2, torch.tensor(1.0, device=poses.device)])
        ray2_world = rot2.T @ ray2_cam
        # Direction from cam1 to cam2
        dir12 = pos2 - pos1
        dir12 = dir12 / (torch.norm(dir12) + 1e-8)
        # Coplanarity: scalar triple product should be zero
        triple = torch.dot(ray1_world, torch.cross(ray2_world, dir12))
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
                 max_iters: int = 1000,
                 device: torch.device = DEVICE):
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
        
        self.init_poses = init_poses_relative.clone().detach()
        self.poses = nn.Parameter(init_poses_relative.clone().detach())
        self.ground_corrs = ground_corrs
        self.img_corrs = img_corrs
        
        # Pre-compute camera intrinsics and correspondence data
        self.camera_intrinsics = get_camera_intrinsics_tensors()
        
        # Convert ground correspondences to relative coordinates
        ground_corrs_relative = []
        for corr in ground_corrs:
            corr_rel = corr.copy()
            world_pt = torch.tensor(corr['world_point'], dtype=torch.float32, device=self.device)
            world_pt_rel = world_pt - self.position_origin
            corr_rel['world_point'] = world_pt_rel.cpu().numpy().tolist()
            ground_corrs_relative.append(corr_rel)
        
        self.ground_data = preprocess_ground_correspondences(ground_corrs_relative)
        self.img_data = preprocess_image_correspondences(img_corrs)
        
        self.optimiser_type = optimiser_type
        self.lr = lr
        self.pose_position_weight = pose_position_weight
        self.pose_orientation_weight = pose_orientation_weight
        self.ground_corr_weight = ground_corr_weight
        self.img_corr_weight = img_corr_weight
        self.max_iters = max_iters

    def compute_rotation_matrices(self, poses: Tensor) -> Tensor:
        """Pre-compute rotation matrices for all cameras"""
        return axis_angle_to_matrix(poses[:, 3:6])  # [N, 3, 3]

    def ground_correspondence_loss_optimized(self, poses: Tensor, rotation_matrices: Tensor) -> Tensor:
        """Optimized ground correspondence loss using batch operations"""
        if len(self.ground_corrs) == 0:
            return torch.tensor(0.0, device=self.device)
        
        fx = self.camera_intrinsics['fx']
        fy = self.camera_intrinsics['fy']
        cx = self.camera_intrinsics['cx']
        cy = self.camera_intrinsics['cy']
        
        # Accumulate losses in a list to avoid breaking computational graph
        loss_terms = []
        
        # Process each camera's ground correspondences in batches
        for cam_idx, corr_indices in self.ground_data['camera_groups'].items():
            if len(corr_indices) == 0:
                continue
                
            # Get all world points and pixels for this camera
            world_pts = self.ground_data['world_points'][corr_indices]  # [num_corrs, 3]
            target_pixels = self.ground_data['pixels'][corr_indices]    # [num_corrs, 2]
            
            # Get camera pose and rotation
            cam_pos = poses[cam_idx, :3]  # [3]
            cam_rot = rotation_matrices[cam_idx]  # [3, 3]
            
            # Batch project all points for this camera
            projected_pixels = project_point(world_pts, cam_pos, cam_rot, fx, fy, cx, cy)  # [num_corrs, 2]
            
            # Compute reprojection errors
            errors = projected_pixels - target_pixels  # [num_corrs, 2]
            squared_errors = torch.sum(errors ** 2, dim=1)  # [num_corrs]
            
            loss_terms.append(torch.sum(squared_errors))
        
        total_loss = sum(loss_terms) if loss_terms else torch.tensor(0.0, device=self.device)
        # Normalize by number of correspondences to keep gradients reasonable
        return total_loss / len(self.ground_corrs) if len(self.ground_corrs) > 0 else total_loss

    def image_coplanarity_loss_optimized(self, poses: Tensor, rotation_matrices: Tensor) -> Tensor:
        """Optimized image coplanarity loss using batch operations"""
        if len(self.img_corrs) == 0:
            return torch.tensor(0.0, device=self.device)
        
        fx = self.camera_intrinsics['fx']
        fy = self.camera_intrinsics['fy']
        cx = self.camera_intrinsics['cx']
        cy = self.camera_intrinsics['cy']
        
        # Get all correspondence data
        pixels1 = self.img_data['pixels1']  # [num_corrs, 2]
        pixels2 = self.img_data['pixels2']  # [num_corrs, 2]
        cam_indices1 = self.img_data['camera_indices1']  # [num_corrs]
        cam_indices2 = self.img_data['camera_indices2']  # [num_corrs]
        
        # Get camera positions and rotations for all correspondences
        pos1 = poses[cam_indices1, :3]  # [num_corrs, 3]
        pos2 = poses[cam_indices2, :3]  # [num_corrs, 3]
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
        ray1_world = torch.bmm(rot1.transpose(1, 2), ray1_cam.unsqueeze(2)).squeeze(2)  # [num_corrs, 3]
        ray2_world = torch.bmm(rot2.transpose(1, 2), ray2_cam.unsqueeze(2)).squeeze(2)  # [num_corrs, 3]
        
        # Direction from cam1 to cam2 (batch operation)
        dir12 = pos2 - pos1  # [num_corrs, 3]
        #dir12 = dir12 / (torch.norm(dir12, dim=1, keepdim=True) + 1e-8)  # [num_corrs, 3]
        
        # Compute coplanarity: scalar triple product (batch operation)
        cross_product = torch.cross(ray2_world, dir12, dim=1)  # [num_corrs, 3]
        triple_products = torch.sum(ray1_world * cross_product, dim=1)  # [num_corrs]
        
        # Sum squared coplanarity errors
        total_loss = torch.sum(triple_products ** 2)
        
        # Normalize by number of correspondences to keep gradients reasonable
        return total_loss / len(self.img_corrs) if len(self.img_corrs) > 0 else total_loss

    def loss(self):
        # Pre-compute rotation matrices once for all loss functions
        rotation_matrices = self.compute_rotation_matrices(self.poses)
        
        l_pos = pose_position_loss(self.poses, self.init_poses)
        l_ori = pose_orientation_loss(self.poses, self.init_poses)
        l2 = self.ground_correspondence_loss_optimized(self.poses, rotation_matrices)
        l3 = self.image_coplanarity_loss_optimized(self.poses, rotation_matrices)
        total = (self.pose_position_weight * l_pos +
                 self.pose_orientation_weight * l_ori +
                 self.ground_corr_weight * l2 +
                 self.img_corr_weight * l3)
        return total, l_pos, l_ori, l2, l3

    def optimise(self):
        params = [self.poses]
        last_losses = None
        if self.optimiser_type.lower() == 'adam':
            optimiser = optim.Adam(params, lr=self.lr)
            scheduler = optim.lr_scheduler.ReduceLROnPlateau(optimiser, mode='min', factor=0.5, patience=100)
            
            # DEBUG: Check optimizer state and parameter setup
            print(f"[DEBUG] Optimizer created. Num param groups: {len(optimiser.param_groups)}")
            print(f"[DEBUG] Params in group 0: {len(optimiser.param_groups[0]['params'])}")
            print(f"[DEBUG] self.poses requires_grad: {self.poses.requires_grad}")
            print(f"[DEBUG] self.poses shape: {self.poses.shape}")
            print(f"[DEBUG] self.poses device: {self.poses.device}")
            print(f"[DEBUG] Initial camera 0 position: {self.poses[0, :3]}")
            
            # Track position evolution
            initial_pos_cam0 = self.poses[0, :3].clone().detach()
            
            for i in range(self.max_iters):
                optimiser.zero_grad()
                total, l_pos, l_ori, l2, l3 = self.loss()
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
                    print(f"[DEBUG] Iter {i} - Loss components: pos={float(l_pos):.4f} ori={float(l_ori):.4f} ground={float(l2):.4f} img={float(l3):.4f}")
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
                
                if i % 10 == 0:
                    # Track total displacement from initial position
                    pos_displacement = torch.norm(self.poses[0, :3] - initial_pos_cam0).item()
                    # Component-wise displacement
                    dx = (self.poses[0, 0] - initial_pos_cam0[0]).item()
                    dy = (self.poses[0, 1] - initial_pos_cam0[1]).item()
                    dz = (self.poses[0, 2] - initial_pos_cam0[2]).item()
                    print(f"Iter {i}: LR: {optimiser.param_groups[0]['lr']:.6f} total={float(total):.6f} pos={float(l_pos):.4f} ori={float(l_ori):.4f} ground={float(l2):.4f} img={float(l3):.4f}")
                    print(f"       Cam0 displacement: Total={pos_displacement:.4f}m  dX={dx:.4f}m  dY={dy:.4f}m  dZ={dz:.4f}m")
                last_losses = (float(total), float(l_pos), float(l_ori), float(l2), float(l3))
        elif self.optimiser_type.lower() == 'lbfgs':
            optimiser = optim.LBFGS(params, lr=0.1, max_iter=20, history_size=10, line_search_fn='strong_wolfe')
            def closure():
                optimiser.zero_grad()
                total, l_pos, l_ori, l2, l3 = self.loss()
                print(f"Iter : total={float(total):.6f} pos={float(l_pos):.4f} ori={float(l_ori):.4f} ground={float(l2):.4f} img={float(l3):.4f}")
                total.backward()
                #torch.nn.utils.clip_grad_norm_(params, max_norm=1)
                return total
            for step in range(self.max_iters // 20):  # LBFGS takes multiple line search steps per call
                optimiser.step(closure)
                # Check if converged or diverged
                #total, l_pos, l_ori, l2, l3 = self.loss()
                #if not torch.isfinite(total) or iteration[0] >= self.max_iters:
                #    break
            total, l_pos, l_ori, l2, l3 = self.loss()
            print(f"Final loss: total={total.item():.6f} pos={l_pos.item():.4f} ori={l_ori.item():.4f} ground={l2.item():.4f} img={l3.item():.4f}")
            last_losses = (float(total), float(l_pos), float(l_ori), float(l2), float(l3))
        else:
            raise ValueError(f"Unknown optimiser type: {self.optimiser_type}")
        
        # Convert back to absolute coordinates
        final_poses = self.poses.detach().clone()
        final_poses[:, :3] += self.position_origin
        
        return final_poses, last_losses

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
        lr=1e-2,
        pose_position_weight=1.0,
        pose_orientation_weight=1.0,
        ground_corr_weight=1.0,
        constant_velocity_weight=10.0,
        img_corr_weight=1.0,
        max_iters=1000
    )
    final_poses, final_losses = optimiser.optimise()
    print("Final poses:", final_poses)
    print("Final losses:", final_losses) 