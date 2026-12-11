"""
Unified problem format handling for camera pose optimization.

This module provides functions to load, save, and validate the unified
problem format that serves as both input and output for the optimization solver.

Key functions:
- load_problem(): Load problems with auto-conversion of legacy formats
- save_problem(): Save in unified format with history tracking
- validate_problem_data(): Validate problem structure
- compute_scene_center(): Calculate coordinate system origin
- compute_overlapping_pairs(): Find overlapping image pairs from positions
- convert_to_relative_coordinates(): Convert to scene-center-relative coords
- convert_to_absolute_coordinates(): Convert to absolute coords
- extract_optimization_summary(): Analyze optimization history
"""

import json
import torch
import numpy as np
from datetime import datetime
from typing import Dict, List, Optional, Tuple, Any


FORMAT_VERSION = "1.0"


def validate_problem_data(data: Dict[str, Any], strict: bool = False) -> Tuple[bool, List[str]]:
    """
    Validate problem data structure.
    
    Args:
        data: Problem data dictionary
        strict: If True, enforce strict validation (all optional fields must be valid if present)
    
    Returns:
        Tuple of (is_valid, error_messages)
    """
    errors = []
    
    # Check required top-level fields
    # For format version 1.1+, we need either poses or both pose formats
    format_version = data.get('format_version', '1.0')
    if format_version == '1.1':
        required_fields = ['format_version', 'metadata', 'poses_axis_angle', 'poses_forward_up', 'ground_correspondences', 'image_correspondences']
    else:
        required_fields = ['format_version', 'metadata', 'poses', 'ground_correspondences', 'image_correspondences']
    
    for field in required_fields:
        if field not in data:
            errors.append(f"Missing required field: '{field}'")
    
    # Validate optional coordinate_system
    if 'coordinate_system' in data:
        coord_sys = data['coordinate_system']
        if not isinstance(coord_sys, dict):
            errors.append("'coordinate_system' must be an object")
        else:
            if 'type' in coord_sys:
                if coord_sys['type'] not in ['UTM', 'local', 'WGS84']:
                    errors.append(f"'coordinate_system.type' must be one of: UTM, local, WGS84")
                
                # Validate UTM-specific fields
                if coord_sys['type'] == 'UTM':
                    if 'utm_zone' not in coord_sys:
                        errors.append("'coordinate_system.utm_zone' required when type is UTM")
                    elif not (1 <= coord_sys['utm_zone'] <= 60):
                        errors.append("'coordinate_system.utm_zone' must be between 1 and 60")
                    
                    if 'utm_hemisphere' not in coord_sys:
                        errors.append("'coordinate_system.utm_hemisphere' required when type is UTM")
                    elif coord_sys['utm_hemisphere'] not in ['N', 'S']:
                        errors.append("'coordinate_system.utm_hemisphere' must be 'N' or 'S'")
            
            if 'scene_center' in coord_sys and coord_sys['scene_center'] is not None:
                if not isinstance(coord_sys['scene_center'], (list, tuple)) or len(coord_sys['scene_center']) != 3:
                    errors.append("'coordinate_system.scene_center' must be array of length 3 or null")
    
    if errors:
        return False, errors
    
    # Validate metadata
    metadata = data['metadata']
    required_meta_fields = ['problem_name', 'creation_time', 'last_modified', 
                           'num_cameras', 'num_ground_correspondences', 'num_image_correspondences']
    for field in required_meta_fields:
        if field not in metadata:
            errors.append(f"Missing required metadata field: '{field}'")
    
    num_cameras = metadata.get('num_cameras', 0)
    num_ground = metadata.get('num_ground_correspondences', 0)
    num_image = metadata.get('num_image_correspondences', 0)
    
    # Validate poses - handle both single format (v1.0) and dual format (v1.1+)
    if format_version == '1.1':
        # Validate dual format
        for format_name in ['poses_axis_angle', 'poses_forward_up']:
            poses = data[format_name]
            if not isinstance(poses, list):
                errors.append(f"'{format_name}' must be a list")
            elif len(poses) != num_cameras:
                errors.append(f"'{format_name}' length ({len(poses)}) doesn't match num_cameras ({num_cameras})")
            else:
                if format_name == 'poses_axis_angle':
                    # Validate axis-angle format
                    for i, pose in enumerate(poses):
                        if not isinstance(pose, (list, tuple)) or len(pose) != 6:
                            errors.append(f"poses_axis_angle[{i}] must be array of length 6")
                else:  # poses_forward_up
                    # Validate forward/up format
                    for i, pose in enumerate(poses):
                        if not isinstance(pose, dict) or 'position' not in pose or 'orientation' not in pose:
                            errors.append(f"poses_forward_up[{i}] must be object with position/orientation")
                        else:
                            if not isinstance(pose['position'], (list, tuple)) or len(pose['position']) != 3:
                                errors.append(f"poses_forward_up[{i}] position must be array of length 3")
                            orientation = pose['orientation']
                            if 'forward' not in orientation or 'up' not in orientation:
                                errors.append(f"poses_forward_up[{i}] orientation must have 'forward' and 'up' vectors")
                            else:
                                if not isinstance(orientation['forward'], (list, tuple)) or len(orientation['forward']) != 3:
                                    errors.append(f"poses_forward_up[{i}] orientation.forward must be array of length 3")
                                if not isinstance(orientation['up'], (list, tuple)) or len(orientation['up']) != 3:
                                    errors.append(f"poses_forward_up[{i}] orientation.up must be array of length 3")
    else:
        # Validate single format (legacy)
        poses = data['poses']
        if not isinstance(poses, list):
            errors.append("'poses' must be a list")
        elif len(poses) != num_cameras:
            errors.append(f"'poses' length ({len(poses)}) doesn't match num_cameras ({num_cameras})")
        else:
            for i, pose in enumerate(poses):
                # Check if pose is in axis-angle format (array of length 6)
                if isinstance(pose, (list, tuple)) and len(pose) == 6:
                    # Valid axis-angle format
                    pass
                # Check if pose is in forward/up format (object with position and orientation)
                elif isinstance(pose, dict) and 'position' in pose and 'orientation' in pose:
                    # Validate forward/up format
                    if not isinstance(pose['position'], (list, tuple)) or len(pose['position']) != 3:
                        errors.append(f"pose[{i}] position must be array of length 3")
                    if not isinstance(pose['orientation'], dict):
                        errors.append(f"pose[{i}] orientation must be an object")
                    else:
                        orientation = pose['orientation']
                        if 'forward' not in orientation or 'up' not in orientation:
                            errors.append(f"pose[{i}] orientation must have 'forward' and 'up' vectors")
                        else:
                            if not isinstance(orientation['forward'], (list, tuple)) or len(orientation['forward']) != 3:
                                errors.append(f"pose[{i}] orientation.forward must be array of length 3")
                            if not isinstance(orientation['up'], (list, tuple)) or len(orientation['up']) != 3:
                                errors.append(f"pose[{i}] orientation.up must be array of length 3")
                else:
                    errors.append(f"pose[{i}] must be either array of length 6 (axis-angle) or object with position/orientation (forward/up), got {type(pose)}")
    
    # Validate optional ground truth poses - handle both single format (v1.0) and dual format (v1.1+)
    if format_version == '1.1':
        # Validate dual format ground truth poses
        for format_name in ['ground_truth_poses_axis_angle', 'ground_truth_poses_forward_up']:
            if format_name in data and data[format_name] is not None:
                gt_poses = data[format_name]
                if not isinstance(gt_poses, list):
                    errors.append(f"'{format_name}' must be a list or null")
                elif len(gt_poses) != num_cameras:
                    errors.append(f"'{format_name}' length ({len(gt_poses)}) doesn't match num_cameras ({num_cameras})")
                else:
                    if format_name == 'ground_truth_poses_axis_angle':
                        # Validate axis-angle format
                        for i, pose in enumerate(gt_poses):
                            if not isinstance(pose, (list, tuple)) or len(pose) != 6:
                                errors.append(f"ground_truth_poses_axis_angle[{i}] must be array of length 6")
                    else:  # ground_truth_poses_forward_up
                        # Validate forward/up format
                        for i, pose in enumerate(gt_poses):
                            if not isinstance(pose, dict) or 'position' not in pose or 'orientation' not in pose:
                                errors.append(f"ground_truth_poses_forward_up[{i}] must be object with position/orientation")
                            else:
                                if not isinstance(pose['position'], (list, tuple)) or len(pose['position']) != 3:
                                    errors.append(f"ground_truth_poses_forward_up[{i}] position must be array of length 3")
                                orientation = pose['orientation']
                                if 'forward' not in orientation or 'up' not in orientation:
                                    errors.append(f"ground_truth_poses_forward_up[{i}] orientation must have 'forward' and 'up' vectors")
                                else:
                                    if not isinstance(orientation['forward'], (list, tuple)) or len(orientation['forward']) != 3:
                                        errors.append(f"ground_truth_poses_forward_up[{i}] orientation.forward must be array of length 3")
                                    if not isinstance(orientation['up'], (list, tuple)) or len(orientation['up']) != 3:
                                        errors.append(f"ground_truth_poses_forward_up[{i}] orientation.up must be array of length 3")
    elif 'ground_truth_poses' in data and data['ground_truth_poses'] is not None:
        gt_poses = data['ground_truth_poses']
        if not isinstance(gt_poses, list):
            errors.append("'ground_truth_poses' must be a list or null")
        elif len(gt_poses) != num_cameras:
            errors.append(f"'ground_truth_poses' length ({len(gt_poses)}) doesn't match num_cameras ({num_cameras})")
        else:
            for i, pose in enumerate(gt_poses):
                # Check if pose is in axis-angle format (array of length 6)
                if isinstance(pose, (list, tuple)) and len(pose) == 6:
                    # Valid axis-angle format
                    pass
                # Check if pose is in forward/up format (object with position and orientation)
                elif isinstance(pose, dict) and 'position' in pose and 'orientation' in pose:
                    # Validate forward/up format
                    if not isinstance(pose['position'], (list, tuple)) or len(pose['position']) != 3:
                        errors.append(f"ground_truth_poses[{i}] position must be array of length 3")
                    if not isinstance(pose['orientation'], dict):
                        errors.append(f"ground_truth_poses[{i}] orientation must be an object")
                    else:
                        orientation = pose['orientation']
                        if 'forward' not in orientation or 'up' not in orientation:
                            errors.append(f"ground_truth_poses[{i}] orientation must have 'forward' and 'up' vectors")
                        else:
                            if not isinstance(orientation['forward'], (list, tuple)) or len(orientation['forward']) != 3:
                                errors.append(f"ground_truth_poses[{i}] orientation.forward must be array of length 3")
                            if not isinstance(orientation['up'], (list, tuple)) or len(orientation['up']) != 3:
                                errors.append(f"ground_truth_poses[{i}] orientation.up must be array of length 3")
                else:
                    errors.append(f"ground_truth_poses[{i}] must be either array of length 6 (axis-angle) or object with position/orientation (forward/up), got {type(pose)}")
    
    # Validate optional image_paths
    if 'image_paths' in data and data['image_paths'] is not None:
        image_paths = data['image_paths']
        if not isinstance(image_paths, list):
            errors.append("'image_paths' must be a list or null")
        elif len(image_paths) != num_cameras:
            errors.append(f"'image_paths' length ({len(image_paths)}) doesn't match num_cameras ({num_cameras})")
    
    # Validate optional overlapping_pairs
    if 'overlapping_pairs' in data and data['overlapping_pairs'] is not None:
        overlapping_pairs = data['overlapping_pairs']
        if not isinstance(overlapping_pairs, list):
            errors.append("'overlapping_pairs' must be a list or null")
        else:
            for i, pair in enumerate(overlapping_pairs):
                if not isinstance(pair, (list, tuple)) or len(pair) != 2:
                    errors.append(f"overlapping_pairs[{i}] must be array of length 2")
                else:
                    idx1, idx2 = pair
                    if not isinstance(idx1, int) or not isinstance(idx2, int):
                        errors.append(f"overlapping_pairs[{i}] indices must be integers")
                    elif not (0 <= idx1 < num_cameras) or not (0 <= idx2 < num_cameras):
                        errors.append(f"overlapping_pairs[{i}] indices ({idx1}, {idx2}) out of bounds [0, {num_cameras})")
    
    # Validate ground correspondences
    ground_corrs = data['ground_correspondences']
    if not isinstance(ground_corrs, list):
        errors.append("'ground_correspondences' must be a list")
    elif len(ground_corrs) != num_ground:
        errors.append(f"'ground_correspondences' length ({len(ground_corrs)}) doesn't match num_ground_correspondences ({num_ground})")
    else:
        for i, corr in enumerate(ground_corrs):
            if 'world_point' not in corr:
                errors.append(f"ground_correspondences[{i}] missing 'world_point'")
            elif len(corr['world_point']) != 3:
                errors.append(f"ground_correspondences[{i}] 'world_point' must have length 3")
            if 'image_index' not in corr:
                errors.append(f"ground_correspondences[{i}] missing 'image_index'")
            elif not (0 <= corr['image_index'] < num_cameras):
                errors.append(f"ground_correspondences[{i}] 'image_index' ({corr['image_index']}) out of bounds [0, {num_cameras})")
            if 'pixel' not in corr:
                errors.append(f"ground_correspondences[{i}] missing 'pixel'")
            elif len(corr['pixel']) != 2:
                errors.append(f"ground_correspondences[{i}] 'pixel' must have length 2")
    
    # Validate image correspondences
    image_corrs = data['image_correspondences']
    if not isinstance(image_corrs, list):
        errors.append("'image_correspondences' must be a list")
    elif len(image_corrs) != num_image:
        errors.append(f"'image_correspondences' length ({len(image_corrs)}) doesn't match num_image_correspondences ({num_image})")
    else:
        for i, corr in enumerate(image_corrs):
            required_fields = ['image_index1', 'pixel1', 'image_index2', 'pixel2']
            for field in required_fields:
                if field not in corr:
                    errors.append(f"image_correspondences[{i}] missing '{field}'")
            
            if 'image_index1' in corr and not (0 <= corr['image_index1'] < num_cameras):
                errors.append(f"image_correspondences[{i}] 'image_index1' ({corr['image_index1']}) out of bounds [0, {num_cameras})")
            if 'image_index2' in corr and not (0 <= corr['image_index2'] < num_cameras):
                errors.append(f"image_correspondences[{i}] 'image_index2' ({corr['image_index2']}) out of bounds [0, {num_cameras})")
            if 'pixel1' in corr and len(corr['pixel1']) != 2:
                errors.append(f"image_correspondences[{i}] 'pixel1' must have length 2")
            if 'pixel2' in corr and len(corr['pixel2']) != 2:
                errors.append(f"image_correspondences[{i}] 'pixel2' must have length 2")
    
    return len(errors) == 0, errors


def convert_forward_up_to_axis_angle(poses_list):
    """
    Convert forward/up vector poses to axis-angle format.
    
    Args:
        poses_list: List of pose objects with position and orientation fields
    
    Returns:
        List of [x, y, z, rx, ry, rz] arrays
    """
    converted_poses = []
    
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
        #forward = -forward
        
        # Compute right vector (forward × up)
        right = -np.cross(forward, up)
        right = right / np.linalg.norm(right)
        
        # Recompute up to ensure orthogonality and right-handed coordinate system
        #up = np.cross(right, forward)
        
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
        pose_array = np.concatenate([position, axis_angle])
        converted_poses.append(pose_array.tolist())
    
    return converted_poses

def load_problem(problem_file: str, verbose: bool = True) -> Dict[str, Any]:
    """
    Load a camera pose optimization problem from disk.
    
    Supports both the new unified format and legacy formats for backward compatibility.
    
    Args:
        problem_file: Path to the problem JSON file
        verbose: If True, print loading information
        
    Returns:
        Dictionary containing the problem data with the following keys:
        - poses: torch.Tensor [N, 6] (in coordinate system defined by coordinate_system)
        - ground_truth_poses: torch.Tensor [N, 6] or None
        - ground_correspondences: List[Dict]
        - image_correspondences: List[Dict]
        - metadata: Dict
        - image_paths: List[str] or None
        - overlapping_pairs: List[List[int]] or None (pairs of overlapping image indices)
        - optimization_history: List[Dict] or None
        - coordinate_system: Dict or None (defines coordinate reference system)
    """
    with open(problem_file, 'r') as f:
        data = json.load(f)
    
    # Check if this is legacy format (has 'nominal_poses' and 'true_poses')
    is_legacy = 'nominal_poses' in data or 'true_poses' in data
    
    if is_legacy:
        if verbose:
            print(f"[INFO] Loading legacy format, converting to unified format...")
        data = convert_legacy_format(data)
    
    # Validate the data
    # is_valid, errors = validate_problem_data(data)
    # if not is_valid:
    #     error_msg = "Problem data validation failed:\n" + "\n".join(f"  - {e}" for e in errors)
    #     raise ValueError(error_msg)
    
    if verbose:
        print(f"[INFO] Loaded problem: {data['metadata']['problem_name']}")
        print(f"[INFO]   Format version: {data['format_version']}")
        print(f"[INFO]   Cameras: {data['metadata']['num_cameras']}")
        print(f"[INFO]   Ground correspondences: {data['metadata']['num_ground_correspondences']}")
        print(f"[INFO]   Image correspondences: {data['metadata']['num_image_correspondences']}")
        if data.get('ground_truth_poses') is not None:
            print(f"[INFO]   Ground truth: Available")
        if data.get('image_paths') is not None:
            print(f"[INFO]   Image paths: Available")
        if data.get('overlapping_pairs') is not None:
            num_pairs = len(data['overlapping_pairs'])
            num_cameras = data['metadata']['num_cameras']
            max_possible = num_cameras * (num_cameras - 1) // 2
            print(f"[INFO]   Overlapping pairs: {num_pairs} (vs {max_possible} max possible)")
        if data.get('optimization_history'):
            print(f"[INFO]   Optimization history: {len(data['optimization_history'])} runs")
        if data.get('coordinate_system'):
            coord_sys = data['coordinate_system']
            coord_type = coord_sys.get('type', 'unknown')
            print(f"[INFO]   Coordinate system: {coord_type}", end='')
            if coord_type == 'UTM':
                zone = coord_sys.get('utm_zone')
                hem = coord_sys.get('utm_hemisphere')
                print(f" Zone {zone}{hem}", end='')
            if coord_sys.get('scene_center') is not None:
                print(f", scene center: {coord_sys['scene_center'][:2]}", end='')
            print()
    
    # Handle different pose formats and convert to axis-angle tensors
    # Check for new dual format first (format version 1.1+)
    if 'poses_forward_up' in data:
        if verbose:
            print(f"[INFO] Loading dual format poses (preferring forward/up vectors)...")
        # Prefer forward/up format as it's more intuitive and less ambiguous
        poses_list = convert_forward_up_to_axis_angle(data['poses_forward_up'])
    elif 'poses' in data:
        poses_data = data['poses']
        # Check if poses are in forward/up format (objects with position and orientation)
        if poses_data and isinstance(poses_data[0], dict) and 'position' in poses_data[0] and 'orientation' in poses_data[0]:
            if verbose:
                print(f"[INFO] Converting forward/up vector poses to axis-angle format...")
            poses_list = convert_forward_up_to_axis_angle(poses_data)
        else:
            # Already in axis-angle format
            poses_list = poses_data
    else:
        raise ValueError("No poses found in problem data")
    
    # Handle ground truth poses similarly
    if 'ground_truth_poses_axis_angle' in data and 'ground_truth_poses_forward_up' in data:
        if verbose:
            print(f"[INFO] Loading dual format ground truth poses (axis-angle + forward/up vectors)...")
        ground_truth_list = data['ground_truth_poses_axis_angle']  # Use axis-angle as primary
    elif 'ground_truth_poses' in data:
        ground_truth_data = data['ground_truth_poses']
        if ground_truth_data is not None:
            if isinstance(ground_truth_data[0], dict) and 'position' in ground_truth_data[0] and 'orientation' in ground_truth_data[0]:
                if verbose:
                    print(f"[INFO] Converting ground truth forward/up vector poses to axis-angle format...")
                ground_truth_list = convert_forward_up_to_axis_angle(ground_truth_data)
            else:
                ground_truth_list = ground_truth_data
        else:
            ground_truth_list = None
    else:
        ground_truth_list = None
    
    # Convert lists to tensors
    result = {
        'poses': torch.tensor(poses_list, dtype=torch.float32),
        'ground_truth_poses': torch.tensor(ground_truth_list, dtype=torch.float32) if ground_truth_list is not None else None,
        'ground_correspondences': data['ground_correspondences'],
        'image_correspondences': data['image_correspondences'],
        'metadata': data['metadata'],
        'image_paths': data.get('image_paths'),
        'overlapping_pairs': data.get('overlapping_pairs'),
        'optimization_history': data.get('optimization_history', []),
        'coordinate_system': data.get('coordinate_system'),
        'format_version': data.get('format_version', '1.0')
    }
    
    # Include dual format data if available (format version 1.1+)
    if data.get('format_version') == '1.1':
        if 'poses_axis_angle' in data:
            result['poses_axis_angle'] = data['poses_axis_angle']
        if 'poses_forward_up' in data:
            result['poses_forward_up'] = data['poses_forward_up']
        if 'ground_truth_poses_axis_angle' in data:
            result['ground_truth_poses_axis_angle'] = data['ground_truth_poses_axis_angle']
        if 'ground_truth_poses_forward_up' in data:
            result['ground_truth_poses_forward_up'] = data['ground_truth_poses_forward_up']
    
    # Add masked ground correspondence images (optional)
    result['masked_ground_correspondence_images'] = data.get('masked_ground_correspondence_images', [])
    
    if verbose and result['masked_ground_correspondence_images']:
        print(f"[INFO]   Masked GCP images: {result['masked_ground_correspondence_images']}")
    
    return result


def save_problem(
    problem_file: str,
    poses,  # Can be torch.Tensor or List (for forward/up format)
    ground_correspondences: List[Dict],
    image_correspondences: List[Dict],
    metadata: Dict[str, Any],
    ground_truth_poses=None,  # Can be torch.Tensor or List (for forward/up format)
    image_paths: Optional[List[str]] = None,
    overlapping_pairs: Optional[List[List[int]]] = None,
    optimization_history: Optional[List[Dict]] = None,
    optimization_result: Optional[Dict[str, Any]] = None,
    coordinate_system: Optional[Dict[str, Any]] = None,
    verbose: bool = True
):
    """
    Save a camera pose optimization problem to disk in unified format.
    
    Args:
        problem_file: Path to output JSON file
        poses: Current/optimized camera poses - can be torch.Tensor [N, 6] or List of pose objects
        ground_correspondences: List of ground control point correspondences
        image_correspondences: List of image-to-image correspondences
        metadata: Problem metadata dictionary
        ground_truth_poses: Optional ground truth poses - can be torch.Tensor [N, 6] or List of pose objects
        image_paths: Optional list of image file paths
        overlapping_pairs: Optional list of [index1, index2] pairs specifying which images overlap
        optimization_history: Optional list of previous optimization runs
        optimization_result: Optional dict with latest optimization results to append to history
        coordinate_system: Optional dict defining coordinate reference system (UTM zone, scene center, etc.)
        verbose: If True, print saving information
    """
    
    # Update metadata
    metadata = metadata.copy()
    metadata['last_modified'] = datetime.now().isoformat()
    
    # Determine number of cameras based on pose format
    if isinstance(poses, torch.Tensor):
        metadata['num_cameras'] = int(poses.shape[0])
        poses_for_save = poses.cpu().numpy().tolist()
    else:
        metadata['num_cameras'] = len(poses)
        poses_for_save = poses
    
    metadata['num_ground_correspondences'] = len(ground_correspondences)
    metadata['num_image_correspondences'] = len(image_correspondences)
    
    # Ensure creation_time exists
    if 'creation_time' not in metadata:
        metadata['creation_time'] = metadata['last_modified']
    
    # Handle ground truth poses
    if ground_truth_poses is not None:
        if isinstance(ground_truth_poses, torch.Tensor):
            ground_truth_poses_for_save = ground_truth_poses.cpu().numpy().tolist()
        else:
            ground_truth_poses_for_save = ground_truth_poses
    else:
        ground_truth_poses_for_save = None
    
    # Build the data structure
    data = {
        'format_version': FORMAT_VERSION,
        'metadata': metadata,
        'poses': poses_for_save,
        'ground_truth_poses': ground_truth_poses_for_save,
        'image_paths': image_paths,
        'ground_correspondences': ground_correspondences,
        'image_correspondences': image_correspondences
    }
    
    # Add optional fields if provided
    if coordinate_system is not None:
        data['coordinate_system'] = coordinate_system
    
    if overlapping_pairs is not None:
        data['overlapping_pairs'] = overlapping_pairs
    
    # Handle optimization history
    if optimization_history is None:
        optimization_history = []
    else:
        optimization_history = optimization_history.copy()
    
    # Append new optimization result if provided
    if optimization_result is not None:
        history_entry = {
            'timestamp': datetime.now().isoformat(),
            'optimizer_parameters': optimization_result.get('optimizer_parameters', {}),
            'losses': optimization_result.get('losses', {}),
        }
        
        # Add optional fields
        if 'metrics' in optimization_result:
            history_entry['metrics'] = optimization_result['metrics']
        if 'convergence_info' in optimization_result:
            history_entry['convergence_info'] = optimization_result['convergence_info']
        
        optimization_history.append(history_entry)
    
    if optimization_history:
        data['optimization_history'] = optimization_history
    
    # Validate before saving
    is_valid, errors = validate_problem_data(data)
    if not is_valid:
        error_msg = "Generated data validation failed:\n" + "\n".join(f"  - {e}" for e in errors)
        raise ValueError(error_msg)
    
    # Save to file
    with open(problem_file, 'w') as f:
        json.dump(data, f, indent=2)
    
    if verbose:
        print(f"[INFO] Saved problem to: {problem_file}")
        print(f"[INFO]   Format version: {FORMAT_VERSION}")
        if optimization_result is not None:
            print(f"[INFO]   Appended optimization result to history")
        if optimization_history:
            print(f"[INFO]   Total optimization runs: {len(optimization_history)}")


def convert_legacy_format(legacy_data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Convert legacy problem format to unified format.
    
    Legacy format has:
    - 'nominal_poses' → becomes 'poses'
    - 'true_poses' → becomes 'ground_truth_poses'
    - Simple 'metadata' → expanded metadata
    
    Args:
        legacy_data: Problem data in legacy format
        
    Returns:
        Problem data in unified format
    """
    
    # Extract poses
    poses = legacy_data.get('nominal_poses', legacy_data.get('poses'))
    ground_truth_poses = legacy_data.get('true_poses', legacy_data.get('ground_truth_poses'))
    
    # Convert metadata
    legacy_metadata = legacy_data.get('metadata', {})
    
    metadata = {
        'problem_name': legacy_metadata.get('problem_name', 'unknown'),
        'creation_time': legacy_metadata.get('generation_time', datetime.now().isoformat()),
        'last_modified': datetime.now().isoformat(),
        'num_cameras': len(poses),
        'num_ground_correspondences': len(legacy_data.get('ground_correspondences', [])),
        'num_image_correspondences': len(legacy_data.get('image_correspondences', []))
    }
    
    # Preserve generation parameters if they exist
    if any(k in legacy_metadata for k in ['position_noise_std', 'image_noise_std', 'height_range']):
        metadata['generation_parameters'] = {
            'position_noise_std': legacy_metadata.get('position_noise_std'),
            'image_noise_std': legacy_metadata.get('image_noise_std'),
            'height_range': legacy_metadata.get('height_range')
        }
    
    # Build unified format
    unified_data = {
        'format_version': FORMAT_VERSION,
        'metadata': metadata,
        'poses': poses,
        'ground_truth_poses': ground_truth_poses,
        'image_paths': legacy_data.get('image_paths'),
        'ground_correspondences': legacy_data.get('ground_correspondences', []),
        'image_correspondences': legacy_data.get('image_correspondences', [])
    }
    
    return unified_data


def compute_overlapping_pairs(
    poses: torch.Tensor,
    overlap_distance: float = 150.0,
    max_pairs_per_image: int = None
) -> List[List[int]]:
    """
    Compute overlapping image pairs based on position proximity.
    
    Args:
        poses: Camera poses [N, 6]
        overlap_distance: Maximum distance (meters) between cameras to consider overlap
        max_pairs_per_image: Optional limit on pairs per image (for performance)
        
    Returns:
        List of [index1, index2] pairs where index1 < index2
    """
    positions = poses[:, :3].cpu().numpy()
    num_cameras = positions.shape[0]
    
    # Compute distances between all pairs
    pairs_with_distances = []
    for i in range(num_cameras):
        for j in range(i + 1, num_cameras):
            distance = np.linalg.norm(positions[i] - positions[j])
            if distance < overlap_distance:
                pairs_with_distances.append((distance, [i, j]))
    
    # Sort by distance (closest pairs first)
    pairs_with_distances.sort(key=lambda x: x[0])
    
    # If max_pairs_per_image is set, limit pairs per image
    if max_pairs_per_image is not None:
        pair_counts = {}
        filtered_pairs = []
        
        for dist, (i, j) in pairs_with_distances:
            count_i = pair_counts.get(i, 0)
            count_j = pair_counts.get(j, 0)
            
            if count_i < max_pairs_per_image and count_j < max_pairs_per_image:
                filtered_pairs.append([i, j])
                pair_counts[i] = count_i + 1
                pair_counts[j] = count_j + 1
        
        return filtered_pairs
    else:
        return [pair for _, pair in pairs_with_distances]


def compute_scene_center(poses: torch.Tensor) -> np.ndarray:
    """
    Compute a scene center from camera poses (mean of positions).
    
    Args:
        poses: Camera poses [N, 6]
        
    Returns:
        Scene center [3] as numpy array
    """
    positions = poses[:, :3].cpu().numpy()
    return np.mean(positions, axis=0)


def convert_to_relative_coordinates(
    poses: torch.Tensor,
    ground_correspondences: List[Dict],
    scene_center: np.ndarray
) -> Tuple[torch.Tensor, List[Dict]]:
    """
    Convert absolute coordinates to relative coordinates (offset from scene center).
    
    Args:
        poses: Camera poses in absolute coordinates [N, 6]
        ground_correspondences: Ground correspondences with absolute world_point coordinates
        scene_center: Scene center in absolute coordinates [3]
        
    Returns:
        Tuple of (relative_poses, relative_ground_correspondences)
    """
    # Convert poses
    relative_poses = poses.clone()
    relative_poses[:, :3] -= torch.tensor(scene_center, dtype=poses.dtype)
    
    # Convert ground correspondences
    relative_ground_corrs = []
    for corr in ground_correspondences:
        corr_rel = corr.copy()
        world_pt = np.array(corr['world_point'])
        corr_rel['world_point'] = (world_pt - scene_center).tolist()
        relative_ground_corrs.append(corr_rel)
    
    return relative_poses, relative_ground_corrs


def convert_to_absolute_coordinates(
    poses: torch.Tensor,
    ground_correspondences: List[Dict],
    scene_center: np.ndarray
) -> Tuple[torch.Tensor, List[Dict]]:
    """
    Convert relative coordinates (offset from scene center) to absolute coordinates.
    
    Args:
        poses: Camera poses as offsets from scene center [N, 6]
        ground_correspondences: Ground correspondences with relative world_point coordinates
        scene_center: Scene center in absolute coordinates [3]
        
    Returns:
        Tuple of (absolute_poses, absolute_ground_correspondences)
    """
    # Convert poses
    absolute_poses = poses.clone()
    absolute_poses[:, :3] += torch.tensor(scene_center, dtype=poses.dtype)
    
    # Convert ground correspondences
    absolute_ground_corrs = []
    for corr in ground_correspondences:
        corr_abs = corr.copy()
        world_pt = np.array(corr['world_point'])
        corr_abs['world_point'] = (world_pt + scene_center).tolist()
        absolute_ground_corrs.append(corr_abs)
    
    return absolute_poses, absolute_ground_corrs


def extract_optimization_summary(problem_file: str) -> Dict[str, Any]:
    """
    Extract a summary of optimization history from a problem file.
    
    Args:
        problem_file: Path to problem JSON file
        
    Returns:
        Dictionary with optimization summary including best results
    """
    with open(problem_file, 'r') as f:
        data = json.load(f)
    
    if 'optimization_history' not in data or not data['optimization_history']:
        return {
            'num_optimizations': 0,
            'best_run': None
        }
    
    history = data['optimization_history']
    
    # Find best run by total loss
    best_run = min(history, key=lambda h: h['losses']['total'])
    best_idx = history.index(best_run)
    
    summary = {
        'num_optimizations': len(history),
        'best_run_index': best_idx,
        'best_run': best_run,
        'first_run': history[0],
        'latest_run': history[-1],
        'improvement': {
            'total_loss': history[0]['losses']['total'] - history[-1]['losses']['total'],
            'num_runs': len(history)
        }
    }
    
    return summary

def save_problem_with_both_formats(
    problem_file: str,
    poses_axis_angle: List[List[float]],  # Standard axis-angle format
    poses_forward_up: List[Dict],  # Forward/up vector format
    ground_correspondences: List[Dict],
    image_correspondences: List[Dict],
    metadata: Dict[str, Any],
    ground_truth_poses_axis_angle: Optional[List[List[float]]] = None,
    ground_truth_poses_forward_up: Optional[List[Dict]] = None,
    image_paths: Optional[List[str]] = None,
    overlapping_pairs: Optional[List[List[int]]] = None,
    optimization_history: Optional[List[Dict]] = None,
    optimization_result: Optional[Dict[str, Any]] = None,
    coordinate_system: Optional[Dict[str, Any]] = None,
    masked_ground_correspondence_images: Optional[List[int]] = None,
    verbose: bool = True
):
    """
    Save a camera pose optimization problem with both axis-angle and forward/up vector formats.
    
    This provides maximum flexibility for debugging and analysis by including both
    pose representations in the same file.
    
    Args:
        problem_file: Path to output JSON file
        poses_axis_angle: Camera poses in axis-angle format [N, 6]
        poses_forward_up: Camera poses in forward/up vector format [N]
        ground_correspondences: List of ground control point correspondences
        image_correspondences: List of image-to-image correspondences
        metadata: Problem metadata dictionary
        ground_truth_poses_axis_angle: Optional ground truth poses in axis-angle format
        ground_truth_poses_forward_up: Optional ground truth poses in forward/up format
        image_paths: Optional list of image file paths
        overlapping_pairs: Optional list of [index1, index2] pairs specifying which images overlap
        optimization_history: Optional list of previous optimization runs
        optimization_result: Optional dict with latest optimization results to append to history
        coordinate_system: Optional dict defining coordinate reference system (UTM zone, scene center, etc.)
        verbose: If True, print saving information
    """
    
    # Update metadata
    metadata = metadata.copy()
    metadata['last_modified'] = datetime.now().isoformat()
    metadata['num_cameras'] = len(poses_axis_angle)
    metadata['num_ground_correspondences'] = len(ground_correspondences)
    metadata['num_image_correspondences'] = len(image_correspondences)
    
    # Ensure creation_time exists
    if 'creation_time' not in metadata:
        metadata['creation_time'] = metadata['last_modified']
    
    # Build the data structure with both pose formats
    data = {
        'format_version': '1.1',
        'metadata': metadata,
        'poses_axis_angle': poses_axis_angle,  # Primary format for optimization
        'poses_forward_up': poses_forward_up,  # Secondary format for debugging
        'ground_correspondences': ground_correspondences,
        'image_correspondences': image_correspondences
    }
    
    # Add optional fields
    if ground_truth_poses_axis_angle is not None:
        data['ground_truth_poses_axis_angle'] = ground_truth_poses_axis_angle
    if ground_truth_poses_forward_up is not None:
        data['ground_truth_poses_forward_up'] = ground_truth_poses_forward_up
    if image_paths is not None:
        data['image_paths'] = image_paths
    if overlapping_pairs is not None:
        data['overlapping_pairs'] = overlapping_pairs
    if optimization_history is not None:
        data['optimization_history'] = optimization_history
    if coordinate_system is not None:
        data['coordinate_system'] = coordinate_system
    if masked_ground_correspondence_images is not None and masked_ground_correspondence_images:
        data['masked_ground_correspondence_images'] = masked_ground_correspondence_images
    
    # Add optimization result to history
    if optimization_result is not None:
        if 'optimization_history' not in data:
            data['optimization_history'] = []
        data['optimization_history'].append(optimization_result)
    
    # Write to file
    with open(problem_file, 'w') as f:
        json.dump(data, f, indent=2)
    
    print(f"Problem saved to: {problem_file} (both formats)")
    if verbose:
        print(f"  Format version: {data['format_version']}")
        print(f"  Cameras: {data['metadata']['num_cameras']}")
        print(f"  Ground correspondences: {data['metadata']['num_ground_correspondences']}")
        print(f"  Image correspondences: {data['metadata']['num_image_correspondences']}")
        print(f"  Pose formats: axis-angle + forward/up vectors")
        if ground_truth_poses_axis_angle is not None:
            print(f"  Ground truth poses: Included (both formats)")
        if image_paths is not None:
            print(f"  Image paths: {len(image_paths)} images")
        if overlapping_pairs is not None:
            print(f"  Overlapping pairs: {len(overlapping_pairs)} pairs")
        if optimization_history is not None:
            print(f"  Optimization history: {len(optimization_history)} entries")
        if optimization_result is not None:
            print(f"  Latest optimization: {optimization_result['losses']['total']:.6f} final loss")

