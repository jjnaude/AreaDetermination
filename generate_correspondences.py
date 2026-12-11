import os
import numpy as np
import torch
from dotenv import load_dotenv
from typing import List, Dict
from solver import get_intrinsics, axis_angle_to_matrix, project_point

load_dotenv()

IMAGE_WIDTH = int(os.getenv('IMAGE_WIDTH'))
IMAGE_HEIGHT = int(os.getenv('IMAGE_HEIGHT'))
HEIGHT_RANGE = float(os.getenv('HEIGHT_RANGE'))

# Helper: backproject pixel to world ray (in camera frame)
def pixel_to_ray(u, v, fx, fy, cx, cy):
    x = (u - cx) / fx
    y = (v - cy) / fy
    ray = np.array([x, y, 1.0])
    ray = ray / np.linalg.norm(ray)
    return ray

def generate_ground_correspondences(poses: torch.Tensor, num: int, height_range: float = None) -> List[Dict]:
    if height_range is None:
        height_range = HEIGHT_RANGE
    N = poses.shape[0]
    fx, fy, cx, cy = get_intrinsics()
    correspondences = []
    for _ in range(num):
        idx = np.random.randint(0, N)
        # 1. Random pixel in image idx
        u = np.random.uniform(0, IMAGE_WIDTH)
        v = np.random.uniform(0, IMAGE_HEIGHT)
        # 2. Random z offset
        z_offset = np.random.uniform(-height_range, height_range)
        # 3. Backproject to world ray
        pos = poses[idx, :3].cpu().numpy()
        rot = axis_angle_to_matrix(poses[idx, 3:6].unsqueeze(0))[0].cpu().numpy()
        ray_cam = pixel_to_ray(u, v, fx, fy, cx, cy)
        ray_world = rot.T @ ray_cam
        ray_world = ray_world / np.linalg.norm(ray_world)
        # 4. Find intersection with plane z = pos[2] + z_offset
        if abs(ray_world[2]) < 1e-6:
            continue  # avoid division by zero
        t = (z_offset - pos[2]) / ray_world[2]
        if t < 0:
            continue  # intersection behind camera
        point3d = pos + t * ray_world
        correspondences.append({
            "world_point": point3d.tolist(),
            "image_index": idx,
            "pixel": [float(u), float(v)]
        })
    return correspondences

def generate_image_correspondences(poses: torch.Tensor, num_per_pair: int, height_range: float = None, noise_std: float = 0.0) -> List[Dict]:
    if height_range is None:
        height_range = HEIGHT_RANGE
    N = poses.shape[0]
    fx, fy, cx, cy = get_intrinsics()
    correspondences = []
    for i in range(N - 1):
        count = 0
        attempts = 0
        while count < num_per_pair and attempts < num_per_pair * 10:
            attempts += 1
            # 1. Random pixel in image i
            u1 = np.random.uniform(0, IMAGE_WIDTH)
            v1 = np.random.uniform(0, IMAGE_HEIGHT)
            # 2. Random z offset
            z_offset = np.random.uniform(-height_range, height_range)
            # 3. Backproject to world ray
            pos1 = poses[i, :3].cpu().numpy()
            rot1 = axis_angle_to_matrix(poses[i, 3:6].unsqueeze(0))[0].cpu().numpy()
            ray_cam = pixel_to_ray(u1, v1, fx, fy, cx, cy)
            ray_world = rot1.T @ ray_cam
            ray_world = ray_world / np.linalg.norm(ray_world)
            # 4. Find intersection with plane z = pos1[2] + z_offset
            if abs(ray_world[2]) < 1e-6:
                continue  # avoid division by zero
            t = (z_offset - pos1[2]) / ray_world[2]
            if t < 0:
                continue  # intersection behind camera
            point3d = pos1 + t * ray_world
            # 5. Project to image i+1
            pos2 = poses[i+1, :3].cpu().numpy()
            rot2 = axis_angle_to_matrix(poses[i+1, 3:6].unsqueeze(0))[0].cpu().numpy()
            pt = point3d.reshape(1, 3)
            cam_pos_t = torch.tensor(pos2, dtype=poses.dtype)
            cam_rot_t = torch.tensor(rot2, dtype=poses.dtype)
            proj2 = project_point(torch.tensor(pt, dtype=poses.dtype), cam_pos_t, cam_rot_t, fx, fy, cx, cy)[0].cpu().numpy()
            u2, v2 = proj2[0], proj2[1]
            # 6. Check if in bounds
            if 0 <= u2 < IMAGE_WIDTH and 0 <= v2 < IMAGE_HEIGHT:
                # Add noise to pixel coordinates if specified
                if noise_std > 0:
                    u1 += np.random.normal(0, noise_std)
                    v1 += np.random.normal(0, noise_std)
                    u2 += np.random.normal(0, noise_std)
                    v2 += np.random.normal(0, noise_std)
                
                correspondences.append({
                    "image_index1": i,
                    "pixel1": [int(u1+0.5), int(v1+0.5)],
                    "image_index2": i+1,
                    "pixel2": [int(u2+0.5), int(v2+0.5)]
                })
                count += 1
    return correspondences

if __name__ == "__main__":
    from generate_test_poses import generate_test_poses
    poses = generate_test_poses()
    ground_corrs = generate_ground_correspondences(poses, num=5, height_range=2.0)
    img_corrs = generate_image_correspondences(poses, num_per_pair=10)
    print("Ground correspondences:")
    for c in ground_corrs:
        print(c)
    print("\nImage correspondences:")
    for c in img_corrs[:10]:
        print(c) 