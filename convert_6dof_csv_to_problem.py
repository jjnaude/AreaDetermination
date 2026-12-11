"""
Convert 6DOF.csv file to unified problem format.

The CSV file contains image filenames, GPS coordinates (lat/lon), altitude,
and orientation (heading, pitch, roll in degrees).

Usage:
    python convert_6dof_csv_to_problem.py viewer-vite/viewer/public/6DOF.csv --output problems/sango_survey.json
"""

import csv
import numpy as np
import torch
import argparse
from datetime import datetime
from scipy.spatial.transform import Rotation
from problem_format import save_problem, compute_scene_center


def latlon_to_utm(lat, lon):
    """
    Convert latitude/longitude to UTM coordinates.
    
    Returns:
        (easting, northing, zone_number, hemisphere)
    """
    try:
        from pyproj import Proj, transform
    except ImportError:
        raise ImportError("pyproj required for lat/lon conversion. Install with: pip install pyproj")
    
    # Determine UTM zone from longitude
    zone_number = int((lon + 180) / 6) + 1
    
    # Determine hemisphere
    hemisphere = 'N' if lat >= 0 else 'S'
    
    # Create projections
    proj_latlon = Proj(proj='latlong', datum='WGS84')
    proj_utm = Proj(proj='utm', zone=zone_number, south=(hemisphere == 'S'), datum='WGS84')
    
    # Transform
    easting, northing = transform(proj_latlon, proj_utm, lon, lat)
    
    return easting, northing, zone_number, hemisphere


def euler_to_axis_angle(heading_deg, pitch_deg, roll_deg, convention='ZYX'):
    """
    Convert Euler angles (heading, pitch, roll) to axis-angle representation.
    
    Args:
        heading_deg: Heading in degrees (rotation about Z-axis, 0=North, clockwise positive)
        pitch_deg: Pitch in degrees (rotation about Y-axis, positive=nose up)
        roll_deg: Roll in degrees (rotation about X-axis, positive=right wing down)
        convention: Euler angle convention (default: ZYX for heading-pitch-roll)
    
    Returns:
        axis_angle: [rx, ry, rz] in radians (axis-angle representation)
    """
    # Convert degrees to radians  
    heading_rad = np.deg2rad(heading_deg)
    pitch_rad = np.deg2rad(pitch_deg)
    roll_rad = np.deg2rad(roll_deg)
    
    # HYPOTHESIS: The pitch angle might need to be negated
    # If CSV pitch=-57° means "nose down by 57°" but the convention expects positive for down,
    # we need to flip the sign
    # OR: The coordinate system might have Z pointing down
    
    # Create rotation from Euler angles
    # Standard aerial photography convention: heading (yaw), pitch, roll
    # scipy uses intrinsic rotations, order='ZYX' means: Z (yaw/heading), then Y (pitch), then X (roll)
    
    # Try negating pitch to see if that fixes the downward direction
    rot = Rotation.from_euler('ZYX', [heading_rad, -pitch_rad, roll_rad], degrees=False)
    
    # CRITICAL: The solver's project_point() expects cam_rot to be WORLD-TO-CAMERA
    # but scipy's rotation represents CAMERA orientation IN world (i.e., CAMERA-TO-WORLD)
    # We need to INVERT the rotation to get WORLD-TO-CAMERA
    rot = rot.inv()
    
    # Convert to axis-angle (rotation vector)
    axis_angle = rot.as_rotvec()
    
    return axis_angle


def parse_6dof_csv(csv_file):
    """
    Parse 6DOF CSV file.
    
    Expected format:
    filename, longitude, latitude, altitude, heading, pitch, roll
    
    Returns:
        List of dictionaries with parsed data
    """
    cameras = []
    
    with open(csv_file, 'r') as f:
        reader = csv.reader(f)
        
        for line_num, row in enumerate(reader, start=1):
            # Skip empty lines
            if not row or len(row) == 0:
                continue
            
            # Parse row
            if len(row) < 7:
                print(f"Warning: Line {line_num} has only {len(row)} fields, expected 7")
                continue
            
            try:
                filename = row[0].strip()
                lon = float(row[1])
                lat = float(row[2])
                altitude = float(row[3])
                heading = float(row[4])
                pitch = float(row[5])
                roll = float(row[6])
                
                cameras.append({
                    'filename': filename,
                    'longitude': lon,
                    'latitude': lat,
                    'altitude': altitude,
                    'heading': heading,
                    'pitch': pitch,
                    'roll': roll
                })
                
            except ValueError as e:
                print(f"Warning: Line {line_num} parsing error: {e}")
                continue
    
    return cameras


def convert_6dof_to_problem(
    csv_file: str,
    output_file: str,
    problem_name: str = None,
    image_dir: str = None,
    use_scene_center: bool = True,
    num_cameras: int = None
):
    """
    Convert 6DOF CSV file to unified problem format.
    
    Args:
        csv_file: Path to 6DOF CSV file
        output_file: Path to output JSON problem file
        problem_name: Name for the problem (defaults to filename)
        image_dir: Optional directory path to prepend to image filenames
        use_scene_center: If True, use scene center for relative coordinates
        num_cameras: Number of cameras to process (None = all cameras)
    """
    
    print("="*60)
    print("CONVERTING 6DOF CSV TO PROBLEM FORMAT")
    print("="*60)
    
    # Parse CSV
    print(f"\nReading: {csv_file}")
    cameras = parse_6dof_csv(csv_file)
    
    if not cameras:
        raise ValueError("No valid camera data found in CSV file")
    
    print(f"Parsed {len(cameras)} cameras from CSV")
    
    # Limit number of cameras if requested
    if num_cameras is not None:
        cameras = cameras[:num_cameras]
        print(f"Using first {len(cameras)} camera(s) for debugging")
    
    # Convert coordinates
    print("\nConverting lat/lon to UTM...")
    utm_data = []
    
    for i, cam in enumerate(cameras):
        easting, northing, zone, hemisphere = latlon_to_utm(
            cam['latitude'],
            cam['longitude']
        )
        
        utm_data.append({
            'easting': easting,
            'northing': northing,
            'altitude': cam['altitude'],
            'zone': zone,
            'hemisphere': hemisphere
        })
        
        if i == 0:
            print(f"  Camera 0: Lat={cam['latitude']:.6f}, Lon={cam['longitude']:.6f}")
            print(f"           → UTM Zone {zone}{hemisphere}: E={easting:.2f}, N={northing:.2f}, Alt={cam['altitude']:.2f}")
    
    # Verify all cameras are in the same UTM zone
    zones = [d['zone'] for d in utm_data]
    hemispheres = [d['hemisphere'] for d in utm_data]
    
    if len(set(zones)) > 1:
        print(f"\n⚠️  Warning: Cameras span multiple UTM zones: {set(zones)}")
        print("    Using zone from first camera")
    
    if len(set(hemispheres)) > 1:
        print(f"\n⚠️  Warning: Cameras span multiple hemispheres: {set(hemispheres)}")
        print("    Using hemisphere from first camera")
    
    utm_zone = zones[0]
    utm_hemisphere = hemispheres[0]
    
    print(f"\nUsing UTM Zone {utm_zone}{utm_hemisphere}")
    
    # Convert orientations
    print("\nConverting orientations (heading/pitch/roll → axis-angle)...")
    orientations = []
    
    for i, cam in enumerate(cameras):
        axis_angle = euler_to_axis_angle(
            cam['heading'],
            cam['pitch'],
            cam['roll']
        )
        orientations.append(axis_angle)
        
        if i == 0:
            print(f"  Camera 0: Heading={cam['heading']}°, Pitch={cam['pitch']}°, Roll={cam['roll']}°")
            print(f"           → Axis-angle: [{axis_angle[0]:.4f}, {axis_angle[1]:.4f}, {axis_angle[2]:.4f}] rad")
            
            # Verify the rotation makes sense (camera should point downward)
            from scipy.spatial.transform import Rotation as R_check
            rot_check = R_check.from_rotvec(axis_angle)
            rot_matrix = rot_check.as_matrix()
            
            # Camera Z-axis in camera frame
            cam_z = np.array([0, 0, 1])
            # Transform to world using R.T (since rotation is WORLD-TO-CAMERA after inversion)
            cam_z_world = rot_matrix.T @ cam_z
            
            print(f"           → Camera optical axis in world: [{cam_z_world[0]:.3f}, {cam_z_world[1]:.3f}, {cam_z_world[2]:.3f}]")
            
            if cam_z_world[2] < -0.3:
                print(f"           ✓ Camera pointing DOWNWARD (world Z = {cam_z_world[2]:.3f})")
            else:
                print(f"           ⚠️  WARNING: Camera may be pointing UP (world Z = {cam_z_world[2]:.3f})")
                print(f"                Expected negative Z for downward-facing aerial camera!")
    
    # Build poses tensor
    poses = []
    for utm, orientation in zip(utm_data, orientations):
        pose = [
            utm['easting'],
            utm['northing'],
            utm['altitude'],
            orientation[0],
            orientation[1],
            orientation[2]
        ]
        poses.append(pose)
    
    poses = torch.tensor(poses, dtype=torch.float32)
    print(f"\nCreated {len(poses)} poses")
    
    # Compute scene center if requested
    coordinate_system = {
        'type': 'UTM',
        'utm_zone': utm_zone,
        'utm_hemisphere': utm_hemisphere,
        'epsg_code': 32700 + utm_zone if utm_hemisphere == 'S' else 32600 + utm_zone
    }
    
    if use_scene_center:
        scene_center_np = compute_scene_center(poses)
        coordinate_system['scene_center'] = scene_center_np.tolist()
        coordinate_system['notes'] = "Coordinates relative to scene center for numerical stability"
        
        # Convert to relative coordinates
        poses[:, :3] -= torch.tensor(scene_center_np, dtype=poses.dtype)
        
        print(f"\nScene center: [{scene_center_np[0]:.2f}, {scene_center_np[1]:.2f}, {scene_center_np[2]:.2f}]")
        print("Coordinates converted to relative offsets")
    
    # Build image paths
    image_paths = []
    for cam in cameras:
        if image_dir:
            path = f"{image_dir}/{cam['filename']}"
        else:
            path = cam['filename']
        image_paths.append(path)
    
    # Compute overlapping pairs (sequential: adjacent images only)
    overlapping_pairs = []
    for i in range(len(cameras) - 1):
        overlapping_pairs.append([i, i + 1])
    
    print(f"\nCreated {len(overlapping_pairs)} overlapping pairs (sequential)")
    print(f"  Pairs: {overlapping_pairs}")
    
    # Create metadata
    if problem_name is None:
        import os
        problem_name = os.path.splitext(os.path.basename(csv_file))[0]
    
    metadata = {
        'problem_name': problem_name,
        'creation_time': datetime.now().isoformat(),
        'num_cameras': len(cameras),
        'num_ground_correspondences': 0,
        'num_image_correspondences': 0,
        'description': f'Converted from {csv_file}. GPS-based initial poses from RTK/PPK survey.',
        'source_file': csv_file
    }
    
    # Save problem file
    print(f"\n" + "="*60)
    print("SAVING PROBLEM FILE")
    print("="*60)
    
    save_problem(
        problem_file=output_file,
        poses=poses,
        ground_correspondences=[],  # No ground correspondences yet
        image_correspondences=[],   # No image correspondences yet
        metadata=metadata,
        ground_truth_poses=None,    # No ground truth available
        image_paths=image_paths,
        overlapping_pairs=overlapping_pairs,
        optimization_history=None,
        optimization_result=None,
        coordinate_system=coordinate_system,
        verbose=True
    )
    
    print(f"\n✅ Conversion complete!")
    print(f"\nNext steps:")
    print(f"  1. Run feature matcher on overlapping pairs to find image correspondences")
    print(f"  2. Add ground control points if available")
    print(f"  3. Run pose optimization to refine positions")
    
    print(f"\nImage paths stored:")
    for i, path in enumerate(image_paths[:3]):
        print(f"  [{i}] {path}")
    if len(image_paths) > 3:
        print(f"  ... and {len(image_paths) - 3} more")


def main():
    parser = argparse.ArgumentParser(
        description="Convert 6DOF CSV to unified problem format",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
CSV Format:
  filename, longitude, latitude, altitude, heading, pitch, roll
  
  - Coordinates: decimal degrees (WGS84)
  - Altitude: meters above ellipsoid
  - Angles: degrees (heading=yaw about Z, pitch about Y, roll about X)

Examples:
  # Single camera for debugging
  python convert_6dof_csv_to_problem.py survey.csv --output problems/survey.json --num-cameras 1
  
  # Basic conversion (all cameras)
  python convert_6dof_csv_to_problem.py survey.csv --output problems/survey.json
  
  # Specify problem name
  python convert_6dof_csv_to_problem.py survey.csv -o problems/survey.json -n "field_survey_001"
  
  # Add image directory prefix
  python convert_6dof_csv_to_problem.py survey.csv -o problems/survey.json --image-dir "images/survey"
        """
    )
    
    parser.add_argument('csv_file', help='Path to 6DOF CSV file')
    parser.add_argument('--output', '-o', required=True, help='Output problem JSON file path')
    parser.add_argument('--name', '-n', default=None, help='Problem name (default: CSV filename)')
    parser.add_argument('--image-dir', '-d', default=None, 
                       help='Directory to prepend to image filenames')
    parser.add_argument('--no-scene-center', action='store_true',
                       help='Store absolute coordinates instead of relative to scene center')
    parser.add_argument('--num-cameras', '-c', type=int, default=None,
                       help='Number of cameras to process (default: all cameras, use 1 for debugging)')
    
    args = parser.parse_args()
    
    convert_6dof_to_problem(
        csv_file=args.csv_file,
        output_file=args.output,
        problem_name=args.name,
        image_dir=args.image_dir,
        use_scene_center=not args.no_scene_center,
        num_cameras=args.num_cameras
    )


if __name__ == "__main__":
    main()

