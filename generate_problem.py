import torch
import numpy as np
import json
import os
from datetime import datetime
from generate_test_poses import generate_test_poses, generate_nominal_poses
from generate_correspondences import generate_ground_correspondences, generate_image_correspondences
from problem_format import save_problem, compute_scene_center, convert_to_relative_coordinates, compute_overlapping_pairs

def generate_and_save_problem(
    problem_name: str,
    num_ground: int = 10,
    num_image_per_pair: int = 20,
    position_noise_std: float = 5.0,
    image_noise_std: float = 0.0,
    height_range: float = None,
    output_dir: str = "problems",
    utm_zone: int = None,
    utm_hemisphere: str = None,
    use_scene_center: bool = True,
    compute_overlaps: bool = True,
    overlap_distance: float = 150.0
):
    """
    Generate a camera pose optimization problem and save it to disk.
    
    Args:
        problem_name: Name for this problem instance
        num_ground: Number of ground correspondences to generate
        num_image_per_pair: Number of image correspondences per adjacent pair
        position_noise_std: Standard deviation of position noise for nominal poses (meters)
        image_noise_std: Standard deviation of pixel noise for image correspondences
        height_range: Range for height offsets (uses .env value if None)
        output_dir: Directory to save problems
        utm_zone: UTM zone number (1-60), if applicable
        utm_hemisphere: UTM hemisphere ('N' or 'S'), if applicable
        use_scene_center: If True, express coordinates relative to scene center
        compute_overlaps: If True, compute overlapping pairs from camera positions
        overlap_distance: Maximum distance (meters) for cameras to be considered overlapping
    """
    
    # Create output directory
    os.makedirs(output_dir, exist_ok=True)
    
    print(f"Generating problem: {problem_name}")
    
    # 1. Generate true poses
    true_poses = generate_test_poses()
    N = true_poses.shape[0]
    print(f"Generated {N} true poses")
    
    # 2. Generate nominal poses (initial estimates)
    nominal_poses = generate_nominal_poses()
    
    # Add position noise to nominal poses
    position_noise = torch.randn_like(nominal_poses[:, :3]) * position_noise_std
    nominal_poses[:, :3] += position_noise
    print(f"Generated nominal poses with {position_noise_std}m position noise")
    
    # 3. Generate correspondences
    ground_corrs = generate_ground_correspondences(true_poses, num=num_ground, height_range=height_range)
    img_corrs = generate_image_correspondences(true_poses, num_per_pair=num_image_per_pair, 
                                             height_range=height_range, noise_std=image_noise_std)
    
    print(f"Generated {len(ground_corrs)} ground correspondences")
    print(f"Generated {len(img_corrs)} image correspondences")
    
    # 4. Create metadata
    metadata = {
        "problem_name": problem_name,
        "creation_time": datetime.now().isoformat(),
        "num_cameras": N,
        "num_ground_correspondences": len(ground_corrs),
        "num_image_correspondences": len(img_corrs),
        "description": f"Synthetic problem with {position_noise_std}m position noise",
        "generation_parameters": {
            "position_noise_std": position_noise_std,
            "image_noise_std": image_noise_std,
            "height_range": height_range
        }
    }
    
    # 5. Create coordinate system information
    coordinate_system = None
    if use_scene_center or utm_zone is not None:
        # Compute scene center from true poses (for stability)
        scene_center_np = compute_scene_center(true_poses)
        
        coordinate_system = {}
        
        # Add UTM information if provided
        if utm_zone is not None:
            coordinate_system['type'] = 'UTM'
            coordinate_system['utm_zone'] = utm_zone
            coordinate_system['utm_hemisphere'] = utm_hemisphere if utm_hemisphere else 'N'
            # Compute EPSG code (simplified - assumes WGS84)
            if utm_hemisphere == 'S':
                coordinate_system['epsg_code'] = 32700 + utm_zone
            else:
                coordinate_system['epsg_code'] = 32600 + utm_zone
        else:
            coordinate_system['type'] = 'local'
        
        # Add scene center if requested
        if use_scene_center:
            coordinate_system['scene_center'] = scene_center_np.tolist()
            coordinate_system['notes'] = "Coordinates are relative to scene center for numerical stability"
            
            # Convert poses and ground correspondences to relative coordinates
            nominal_poses, ground_corrs = convert_to_relative_coordinates(
                nominal_poses, ground_corrs, scene_center_np
            )
            true_poses, _ = convert_to_relative_coordinates(
                true_poses, [], scene_center_np
            )
            
            print(f"Using scene center: {scene_center_np}")
            print(f"Coordinates stored as offsets from scene center")
    
    # 6. Compute overlapping pairs if requested
    overlapping_pairs = None
    if compute_overlaps:
        # Use true poses for computing overlaps (more accurate)
        overlapping_pairs = compute_overlapping_pairs(
            true_poses,
            overlap_distance=overlap_distance
        )
        print(f"Computed {len(overlapping_pairs)} overlapping pairs (distance < {overlap_distance}m)")
    
    # 7. Save to disk using unified format
    filename = os.path.join(output_dir, f"{problem_name}.json")
    save_problem(
        problem_file=filename,
        poses=nominal_poses,
        ground_correspondences=ground_corrs,
        image_correspondences=img_corrs,
        metadata=metadata,
        ground_truth_poses=true_poses,
        image_paths=None,
        overlapping_pairs=overlapping_pairs,
        optimization_history=None,
        optimization_result=None,
        coordinate_system=coordinate_system,
        verbose=True
    )
    
    return filename

def generate_benchmark_set(
    base_name: str = "benchmark",
    num_problems: int = 5,
    output_dir: str = "problems",
    **kwargs
):
    """
    Generate a set of benchmark problems with different random seeds.
    
    Args:
        base_name: Base name for the problem set
        num_problems: Number of problems to generate
        output_dir: Directory to save problems
        **kwargs: Additional arguments passed to generate_and_save_problem
    """
    
    problem_files = []
    
    for i in range(num_problems):
        # Set different random seed for each problem
        np.random.seed(42 + i)  # Different seed for each problem
        torch.manual_seed(42 + i)
        
        problem_name = f"{base_name}_{i:02d}"
        filename = generate_and_save_problem(problem_name, output_dir=output_dir, **kwargs)
        problem_files.append(filename)
    
    # Save benchmark metadata
    benchmark_metadata = {
        "benchmark_name": base_name,
        "num_problems": num_problems,
        "problem_files": problem_files,
        "generation_time": datetime.now().isoformat(),
        "parameters": kwargs
    }
    
    metadata_filename = os.path.join(output_dir, f"{base_name}_metadata.json")
    with open(metadata_filename, 'w') as f:
        json.dump(benchmark_metadata, f, indent=2)
    
    print(f"\nBenchmark set saved:")
    print(f"  Metadata: {metadata_filename}")
    print(f"  Problems: {len(problem_files)} files")
    
    return problem_files

if __name__ == "__main__":
    # Example: Generate a single problem with coordinate system and overlapping pairs
    generate_and_save_problem(
        problem_name="test_problem",
        num_ground=10,
        num_image_per_pair=20,
        position_noise_std=5.0,
        image_noise_std=1.0,
        utm_zone=10,
        utm_hemisphere='N',
        use_scene_center=True,
        compute_overlaps=True,
        overlap_distance=150.0
    )
    
    # Example: Generate a benchmark set
    # generate_benchmark_set(
    #     base_name="standard_benchmark",
    #     num_problems=5,
    #     num_ground=10,
    #     num_image_per_pair=20,
    #     position_noise_std=5.0,
    #     image_noise_std=1.0
    # ) 