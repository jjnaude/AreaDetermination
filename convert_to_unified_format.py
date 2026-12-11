"""
Convert legacy problem files to the new unified format.

Usage:
    python convert_to_unified_format.py problems/test_problem.json
    python convert_to_unified_format.py problems/*.json
"""

import sys
import glob
from problem_format import load_problem, save_problem


def convert_file(input_file: str, output_file: str = None):
    """
    Convert a problem file to the unified format.
    
    Args:
        input_file: Path to input problem file (legacy or unified)
        output_file: Path to output file (defaults to overwriting input)
    """
    if output_file is None:
        output_file = input_file
    
    print(f"Converting: {input_file}")
    
    try:
        # Load problem (automatically handles legacy format)
        problem_data = load_problem(input_file, verbose=False)
        
        # Save in unified format
        save_problem(
            problem_file=output_file,
            poses=problem_data['poses'],
            ground_correspondences=problem_data['ground_correspondences'],
            image_correspondences=problem_data['image_correspondences'],
            metadata=problem_data['metadata'],
            ground_truth_poses=problem_data.get('ground_truth_poses'),
            image_paths=problem_data.get('image_paths'),
            optimization_history=problem_data.get('optimization_history', []),
            optimization_result=None,
            verbose=False
        )
        
        print(f"  ✓ Converted successfully to: {output_file}")
        return True
        
    except Exception as e:
        print(f"  ✗ Error: {str(e)}")
        return False


def main():
    if len(sys.argv) < 2:
        print("Usage: python convert_to_unified_format.py <problem_file_or_pattern>")
        print("\nExamples:")
        print("  python convert_to_unified_format.py problems/test_problem.json")
        print("  python convert_to_unified_format.py 'problems/*.json'")
        sys.exit(1)
    
    # Handle glob patterns
    pattern = sys.argv[1]
    files = glob.glob(pattern)
    
    if not files:
        print(f"No files found matching: {pattern}")
        sys.exit(1)
    
    print(f"Found {len(files)} file(s) to convert\n")
    
    success_count = 0
    for file_path in files:
        if convert_file(file_path):
            success_count += 1
        print()
    
    print(f"Conversion complete: {success_count}/{len(files)} files converted successfully")


if __name__ == "__main__":
    main()

