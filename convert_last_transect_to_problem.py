"""
Convert last_transect.csv to unified problem format.

The CSV file contains: name, longitude, latitude, altitude (AMSL)
The name format is XXXX.YYYY where YYYY identifies the image file.

Usage:
    python convert_last_transect_to_problem.py viewer-vite/viewer/public/last_transect.csv --output problems/last_transect_problem.json
"""

import csv
import json
import numpy as np
import argparse
from datetime import datetime


def latlon_to_utm(lat, lon):
    """
    Convert latitude/longitude to UTM coordinates.
    
    Returns:
        (easting, northing, zone_number, hemisphere)
    """
    try:
        from pyproj import Transformer
    except ImportError:
        raise ImportError("pyproj required for lat/lon conversion. Install with: pip install pyproj")
    
    # Determine UTM zone from longitude
    zone_number = int((lon + 180) / 6) + 1
    
    # Determine hemisphere
    hemisphere = 'N' if lat >= 0 else 'S'
    
    # Create EPSG code for the UTM zone
    # EPSG:326XX for northern hemisphere, EPSG:327XX for southern hemisphere
    epsg_code = 32600 + zone_number if hemisphere == 'N' else 32700 + zone_number
    
    # Create transformer from WGS84 (EPSG:4326) to UTM
    transformer = Transformer.from_crs("EPSG:4326", f"EPSG:{epsg_code}", always_xy=True)
    
    # Transform (lon, lat) to (easting, northing)
    easting, northing = transformer.transform(lon, lat)
    
    return easting, northing, zone_number, hemisphere


def parse_last_transect_csv(csv_file):
    """
    Parse last_transect CSV file.
    
    Expected format:
    name, longitude, latitude, altitude
    
    Returns:
        List of dictionaries with parsed data
    """
    cameras = []
    
    with open(csv_file, 'r') as f:
        reader = csv.reader(f)
        
        for line_num, row in enumerate(reader, start=1):
            # Skip empty lines
            if not row or len(row) == 0 or row[0].strip() == '':
                continue
            
            # Parse row
            if len(row) < 4:
                print(f"Warning: Line {line_num} has only {len(row)} fields, expected 4")
                continue
            
            try:
                name = row[0].strip()
                lat = float(row[1])
                lon = float(row[2])
                altitude = float(row[3])
                
                # Extract last 4 digits from name (format: XXXX.YYYY)
                # Split by '.' and get the last part
                parts = name.split('.')
                if len(parts) != 2:
                    print(f"Warning: Line {line_num} name format unexpected: {name}")
                    continue
                
                last_digits = parts[1]
                
                # Build filename: Sango_L_B__0<digits>_D3_04092024.JPG
                filename = f"Sango_L_B__0{last_digits}_D3_04092024.JPG"
                
                cameras.append({
                    'name': name,
                    'filename': filename,
                    'longitude': lon,
                    'latitude': lat,
                    'altitude': altitude
                })
                
            except ValueError as e:
                print(f"Warning: Line {line_num} parsing error: {e}")
                continue
    
    return cameras


def load_average_forward_from_gt(gt_file):
    """
    Load ground truth file and compute average forward vector.
    
    Args:
        gt_file: Path to sango_survey_gt.json
        
    Returns:
        Average forward vector as numpy array [3]
    """
    print(f"\nLoading ground truth from: {gt_file}")
    
    with open(gt_file, 'r') as f:
        data = json.load(f)
    
    # Extract forward vectors from poses_forward_up
    forward_vectors = []
    
    if 'poses_forward_up' in data:
        for pose in data['poses_forward_up']:
            if 'orientation' in pose and 'forward' in pose['orientation']:
                forward = pose['orientation']['forward']
                forward_vectors.append(forward)
    
    if not forward_vectors:
        raise ValueError("No forward vectors found in ground truth file")
    
    # Compute average
    forward_array = np.array(forward_vectors)
    avg_forward = np.mean(forward_array, axis=0)
    
    # Normalize to unit vector
    avg_forward = avg_forward / np.linalg.norm(avg_forward)
    
    print(f"Computed average forward vector from {len(forward_vectors)} poses")
    print(f"Average forward: [{avg_forward[0]:.6f}, {avg_forward[1]:.6f}, {avg_forward[2]:.6f}]")
    
    return avg_forward


def compute_up_vector(forward):
    """
    Compute up vector orthogonal to forward with maximum dot product with (0,0,1).
    
    Args:
        forward: Forward vector [3]
        
    Returns:
        Up vector [3]
    """
    forward = np.array(forward)
    world_up = np.array([0.0, 0.0, -1.0])
    
    # Project world_up onto the plane perpendicular to forward
    # up = world_up - (world_up · forward) * forward
    projection = np.dot(world_up, forward) * forward
    up = world_up - projection
    
    # Normalize
    up_norm = np.linalg.norm(up)
    
    if up_norm < 1e-6:
        # Forward is parallel to world_up, use a different reference
        # Use world_y = [0, 1, 0] instead
        world_y = np.array([0.0, 1.0, 0.0])
        projection = np.dot(world_y, forward) * forward
        up = world_y - projection
        up = up / np.linalg.norm(up)
    else:
        up = up / up_norm
    
    # Verify orthogonality
    dot_product = np.dot(forward, up)
    if abs(dot_product) > 1e-3:
        print(f"Warning: forward·up = {dot_product:.6f} (should be ~0)")
    
    return up


def convert_last_transect_to_problem(
    csv_file: str,
    output_file: str,
    gt_file: str,
    problem_name: str = None,
    image_dir: str = "images",
    use_scene_center: bool = True
):
    """
    Convert last_transect CSV file to unified problem format.
    
    Args:
        csv_file: Path to last_transect CSV file
        output_file: Path to output JSON problem file
        gt_file: Path to ground truth JSON file for forward vector
        problem_name: Name for the problem (defaults to filename)
        image_dir: Directory path to prepend to image filenames
        use_scene_center: If True, use scene center for relative coordinates
    """
    
    print("="*60)
    print("CONVERTING LAST_TRANSECT CSV TO PROBLEM FORMAT")
    print("="*60)
    
    # Parse CSV
    print(f"\nReading: {csv_file}")
    cameras = parse_last_transect_csv(csv_file)
    
    if not cameras:
        raise ValueError("No valid camera data found in CSV file")
    
    print(f"Parsed {len(cameras)} cameras from CSV")
    
    # Load average forward vector from ground truth
    avg_forward = load_average_forward_from_gt(gt_file)
    
    # Compute up vector
    up_vector = compute_up_vector(avg_forward)
    print(f"Computed up vector: [{up_vector[0]:.6f}, {up_vector[1]:.6f}, {up_vector[2]:.6f}]")
    print(f"Dot product with (0,0,1): {np.dot(up_vector, [0, 0, 1]):.6f}")
    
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
            print(f"           -> UTM Zone {zone}{hemisphere}: E={easting:.2f}, N={northing:.2f}, Alt={cam['altitude']:.2f}")
    
    # Verify all cameras are in the same UTM zone
    zones = [d['zone'] for d in utm_data]
    hemispheres = [d['hemisphere'] for d in utm_data]
    
    if len(set(zones)) > 1:
        print(f"\nWarning: Cameras span multiple UTM zones: {set(zones)}")
        print("    Using zone from first camera")
    
    if len(set(hemispheres)) > 1:
        print(f"\nWarning: Cameras span multiple hemispheres: {set(hemispheres)}")
        print("    Using hemisphere from first camera")
    
    utm_zone = zones[0]
    utm_hemisphere = hemispheres[0]
    
    print(f"\nUsing UTM Zone {utm_zone}{utm_hemisphere}")
    
    # Build poses using forward/up orientation format
    print("\nBuilding poses with forward/up orientation...")
    poses = []
    
    for utm in utm_data:
        # Create pose as dictionary with forward/up orientation
        pose = {
            'position': [
                utm['easting'],
                utm['northing'],
                utm['altitude']
            ],
            'orientation': {
                'forward': avg_forward.tolist(),
                'up': up_vector.tolist()
            }
        }
        poses.append(pose)
    
    print(f"Created {len(poses)} poses with forward/up orientation")
    
    # Compute scene center if requested
    coordinate_system = {
        'type': 'UTM',
        'utm_zone': utm_zone,
        'utm_hemisphere': utm_hemisphere,
        'epsg_code': 32700 + utm_zone if utm_hemisphere == 'S' else 32600 + utm_zone
    }
    
    if use_scene_center:
        # Extract positions for scene center calculation
        positions = np.array([[p['position'][0], p['position'][1], p['position'][2]] for p in poses])
        scene_center_np = np.mean(positions, axis=0)
        
        coordinate_system['scene_center'] = scene_center_np.tolist()
        coordinate_system['notes'] = "Coordinates relative to scene center for numerical stability"
        
        # Convert to relative coordinates
        for pose in poses:
            pose['position'][0] -= scene_center_np[0]
            pose['position'][1] -= scene_center_np[1]
            pose['position'][2] -= scene_center_np[2]
        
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
    
    print(f"\nBuilt {len(image_paths)} image paths")
    print(f"  First: {image_paths[0]}")
    print(f"  Last: {image_paths[-1]}")
    
    # Compute overlapping pairs (sequential: adjacent images only)
    overlapping_pairs = []
    for i in range(len(cameras) - 1):
        overlapping_pairs.append([i, i + 1])
    
    print(f"\nCreated {len(overlapping_pairs)} overlapping pairs (sequential)")
    print(f"  First pair: {overlapping_pairs[0]}")
    print(f"  Last pair: {overlapping_pairs[-1]}")
    
    # Create metadata
    if problem_name is None:
        import os
        problem_name = os.path.splitext(os.path.basename(csv_file))[0]
    
    metadata = {
        'problem_name': problem_name,
        'creation_time': datetime.now().isoformat(),
        'last_modified': datetime.now().isoformat(),
        'num_cameras': len(cameras),
        'num_ground_correspondences': 0,
        'num_image_correspondences': 0,
        'description': f'Converted from {csv_file}. GPS-based initial poses with average orientation from ground truth.',
        'source_file': csv_file,
        'ground_truth_source': gt_file
    }
    
    # Prepare data dictionary for JSON output
    problem_data = {
        'format_version': '1.2',
        'metadata': metadata,
        'coordinate_system': coordinate_system,
        'poses_forward_up': poses,
        'ground_truth_poses': None,
        'image_paths': image_paths,
        'overlapping_pairs': overlapping_pairs,
        'ground_correspondences': [],
        'image_correspondences': [],
        'optimization_history': []
    }
    
    # Save problem file
    print(f"\n" + "="*60)
    print("SAVING PROBLEM FILE")
    print("="*60)
    print(f"Output: {output_file}")
    
    with open(output_file, 'w') as f:
        json.dump(problem_data, f, indent=2)
    
    print(f"\n[SUCCESS] Conversion complete!")
    print(f"\nProblem summary:")
    print(f"  - {len(cameras)} camera poses")
    print(f"  - {len(overlapping_pairs)} overlapping pairs")
    print(f"  - 0 ground correspondences")
    print(f"  - 0 image correspondences")
    print(f"  - Forward/up orientation format")
    print(f"  - Scene center: {coordinate_system.get('scene_center', 'N/A')}")
    
    print(f"\nNext steps:")
    print(f"  1. Run feature matcher on overlapping pairs to find image correspondences")
    print(f"  2. Add ground control points if available")
    print(f"  3. Run pose optimization to refine positions")


def main():
    parser = argparse.ArgumentParser(
        description="Convert last_transect CSV to unified problem format",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
CSV Format:
  name, longitude, latitude, altitude
  
  - name: Format XXXX.YYYY where YYYY identifies the image
  - Coordinates: decimal degrees (WGS84)
  - Altitude: meters above mean sea level (AMSL)

Examples:
  python convert_last_transect_to_problem.py viewer-vite/viewer/public/last_transect.csv \\
      --output problems/last_transect_problem.json \\
      --gt viewer-vite/viewer/public/sango_survey_gt.json
        """
    )
    
    parser.add_argument('csv_file', help='Path to last_transect CSV file')
    parser.add_argument('--output', '-o', required=True, help='Output problem JSON file path')
    parser.add_argument('--gt', '-g', required=True, help='Path to ground truth JSON file for forward vector')
    parser.add_argument('--name', '-n', default=None, help='Problem name (default: CSV filename)')
    parser.add_argument('--image-dir', '-d', default='', 
                       help='Directory to prepend to image filenames (default: images)')
    parser.add_argument('--no-scene-center', action='store_true',
                       help='Store absolute coordinates instead of relative to scene center')
    
    args = parser.parse_args()
    
    convert_last_transect_to_problem(
        csv_file=args.csv_file,
        output_file=args.output,
        gt_file=args.gt,
        problem_name=args.name,
        image_dir=args.image_dir,
        use_scene_center=not args.no_scene_center
    )


if __name__ == "__main__":
    main()

