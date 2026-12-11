"""
Utility script to add overlapping_pairs to existing problem files.

This script computes overlapping image pairs from camera positions and
adds them to problem files that don't have this field.

Usage:
    python add_overlapping_pairs.py problems/my_survey.json --distance 150
    python add_overlapping_pairs.py "problems/*.json" --distance 200 --max-per-image 8
"""

import sys
import argparse
import glob
from problem_format import load_problem, save_problem, compute_overlapping_pairs


def add_overlapping_pairs_to_file(
    input_file: str,
    overlap_distance: float = 150.0,
    max_pairs_per_image: int = None,
    output_file: str = None,
    force: bool = False
):
    """
    Add overlapping_pairs field to a problem file.
    
    Args:
        input_file: Path to input problem file
        overlap_distance: Maximum distance for overlap (meters)
        max_pairs_per_image: Optional limit on pairs per image
        output_file: Path to output file (defaults to overwriting input)
        force: If True, recompute even if overlapping_pairs already exists
    """
    if output_file is None:
        output_file = input_file
    
    print(f"Processing: {input_file}")
    
    try:
        # Load problem
        data = load_problem(input_file, verbose=False)
        
        # Check if overlapping_pairs already exists
        if data.get('overlapping_pairs') is not None and not force:
            print(f"  ⓘ Already has {len(data['overlapping_pairs'])} overlapping pairs (use --force to recompute)")
            return True
        
        # Compute overlapping pairs from poses
        overlapping_pairs = compute_overlapping_pairs(
            data['poses'],
            overlap_distance=overlap_distance,
            max_pairs_per_image=max_pairs_per_image
        )
        
        print(f"  ✓ Computed {len(overlapping_pairs)} overlapping pairs (distance < {overlap_distance}m)")
        
        # Save with overlapping pairs
        save_problem(
            problem_file=output_file,
            poses=data['poses'],
            ground_correspondences=data['ground_correspondences'],
            image_correspondences=data['image_correspondences'],
            metadata=data['metadata'],
            ground_truth_poses=data.get('ground_truth_poses'),
            image_paths=data.get('image_paths'),
            overlapping_pairs=overlapping_pairs,
            optimization_history=data.get('optimization_history', []),
            optimization_result=None,
            coordinate_system=data.get('coordinate_system'),
            verbose=False
        )
        
        # Calculate reduction
        num_cameras = len(data['poses'])
        max_possible = num_cameras * (num_cameras - 1) // 2
        reduction = (max_possible - len(overlapping_pairs)) / max_possible * 100
        
        print(f"  ✓ Saved to: {output_file}")
        print(f"  ⚡ Reduction: {len(overlapping_pairs)} vs {max_possible} pairs ({reduction:.1f}% fewer)")
        
        return True
        
    except Exception as e:
        print(f"  ✗ Error: {str(e)}")
        return False


def main():
    parser = argparse.ArgumentParser(
        description="Add overlapping_pairs field to problem files",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Add to single file with default 150m distance
  python add_overlapping_pairs.py problems/survey.json
  
  # Use custom overlap distance
  python add_overlapping_pairs.py problems/survey.json --distance 200
  
  # Limit pairs per image for dense surveys
  python add_overlapping_pairs.py problems/survey.json --max-per-image 8
  
  # Process all files in directory
  python add_overlapping_pairs.py "problems/*.json" --distance 150
  
  # Recompute even if already present
  python add_overlapping_pairs.py problems/survey.json --force
        """
    )
    
    parser.add_argument('input', help='Problem file path or glob pattern')
    parser.add_argument('--distance', '-d', type=float, default=150.0,
                       help='Overlap distance threshold in meters (default: 150)')
    parser.add_argument('--max-per-image', '-m', type=int, default=None,
                       help='Maximum pairs per image (default: unlimited)')
    parser.add_argument('--force', '-f', action='store_true',
                       help='Recompute even if overlapping_pairs already exists')
    parser.add_argument('--output', '-o', default=None,
                       help='Output file path (default: overwrite input)')
    
    args = parser.parse_args()
    
    # Handle glob patterns
    files = glob.glob(args.input)
    
    if not files:
        print(f"❌ No files found matching: {args.input}")
        sys.exit(1)
    
    print(f"Found {len(files)} file(s) to process")
    print(f"Settings: distance={args.distance}m", end='')
    if args.max_per_image:
        print(f", max_per_image={args.max_per_image}", end='')
    print("\n")
    
    success_count = 0
    for file_path in files:
        if add_overlapping_pairs_to_file(
            file_path,
            overlap_distance=args.distance,
            max_pairs_per_image=args.max_per_image,
            output_file=args.output,
            force=args.force
        ):
            success_count += 1
        print()
    
    print(f"✅ Complete: {success_count}/{len(files)} files processed successfully")
    
    if success_count < len(files):
        sys.exit(1)


if __name__ == "__main__":
    main()

