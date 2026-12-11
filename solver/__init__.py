"""
Camera Pose Optimization Solver

This module provides PyTorch-based optimization for camera poses using
ground correspondences and image correspondences.
"""

from .camera_pose_optimiser import (
    CameraPoseOptimiser,
    axis_angle_to_matrix,
    get_intrinsics,
    project_point,
    DEVICE,
    get_camera_intrinsics_tensors,
    preprocess_ground_correspondences,
    preprocess_image_correspondences,
)

__all__ = [
    'CameraPoseOptimiser',
    'axis_angle_to_matrix',
    'get_intrinsics',
    'project_point',
    'DEVICE',
    'get_camera_intrinsics_tensors',
    'preprocess_ground_correspondences',
    'preprocess_image_correspondences',
]


