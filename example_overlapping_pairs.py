"""
Example: Using Overlapping Pairs for Efficient Feature Matching

This script demonstrates how to use the overlapping_pairs field to optimize
feature matching by only processing image pairs that are known to overlap.
"""

from problem_format import load_problem, compute_overlapping_pairs
import numpy as np


def example_without_overlapping_pairs(num_images):
    """
    Traditional approach: match all pairs (O(N²))
    """
    print(f"Without overlapping_pairs - Testing all {num_images} images:")
    
    num_pairs = 0
    for i in range(num_images):
        for j in range(i + 1, num_images):
            # Would run expensive feature matching here
            num_pairs += 1
    
    print(f"  Total pairs to match: {num_pairs}")
    print(f"  Complexity: O(N²) = O({num_images}²)")
    return num_pairs


def example_with_overlapping_pairs(problem_file):
    """
    Optimized approach: only match pairs listed in overlapping_pairs
    """
    data = load_problem(problem_file, verbose=False)
    overlapping_pairs = data.get('overlapping_pairs')
    num_images = len(data['poses'])
    
    print(f"\nWith overlapping_pairs - {num_images} images:")
    
    if overlapping_pairs:
        print(f"  Pairs to match (from file): {len(overlapping_pairs)}")
        print(f"  Reduction: {len(overlapping_pairs)} vs {num_images*(num_images-1)//2} (all pairs)")
        print(f"  Speedup: {(num_images*(num_images-1)//2) / len(overlapping_pairs):.1f}x faster")
        
        # Example: Process only the specified pairs
        for idx1, idx2 in overlapping_pairs[:3]:  # Show first 3
            print(f"    Matching images {idx1} ↔ {idx2}")
        if len(overlapping_pairs) > 3:
            print(f"    ... and {len(overlapping_pairs) - 3} more pairs")
        
        return len(overlapping_pairs)
    else:
        print("  No overlapping_pairs specified - would need to match all pairs")
        return num_images * (num_images - 1) // 2


def compute_and_save_overlaps_example():
    """
    Example: Computing overlapping pairs from camera positions
    """
    print("\n" + "="*60)
    print("COMPUTING OVERLAPPING PAIRS FROM POSITIONS")
    print("="*60)
    
    from generate_problem import generate_and_save_problem
    
    # Generate a problem with overlapping pairs
    print("\nGenerating problem with auto-computed overlaps...")
    generate_and_save_problem(
        problem_name="example_with_overlaps",
        num_ground=5,
        num_image_per_pair=10,
        position_noise_std=5.0,
        output_dir="problems",
        compute_overlaps=True,
        overlap_distance=150.0  # Cameras within 150m considered overlapping
    )
    
    # Load and inspect
    data = load_problem("problems/example_with_overlaps.json", verbose=False)
    overlapping_pairs = data['overlapping_pairs']
    
    print(f"\nGenerated {len(overlapping_pairs)} overlapping pairs:")
    for idx1, idx2 in overlapping_pairs:
        pos1 = data['poses'][idx1][:3].numpy()
        pos2 = data['poses'][idx2][:3].numpy()
        dist = np.linalg.norm(pos1 - pos2)
        print(f"  Pair [{idx1}, {idx2}]: distance = {dist:.1f}m")


def matching_workflow_example():
    """
    Example: Complete feature matching workflow using overlapping pairs
    """
    print("\n" + "="*60)
    print("FEATURE MATCHING WORKFLOW")
    print("="*60)
    
    # Load problem
    data = load_problem("problems/example_with_overlaps.json", verbose=False)
    overlapping_pairs = data.get('overlapping_pairs')
    image_paths = data.get('image_paths')
    
    print(f"\nProblem: {data['metadata']['problem_name']}")
    print(f"Images: {len(data['poses'])}")
    
    if overlapping_pairs is None:
        print("\n⚠️  No overlapping_pairs specified!")
        print("Computing from camera positions...")
        overlapping_pairs = compute_overlapping_pairs(
            data['poses'],
            overlap_distance=150.0
        )
        print(f"✓ Computed {len(overlapping_pairs)} pairs")
    else:
        print(f"✓ Using {len(overlapping_pairs)} pre-computed pairs")
    
    # Simulate feature matching workflow
    print("\nFeature matching workflow:")
    all_matches = []
    
    for idx1, idx2 in overlapping_pairs:
        print(f"  Processing pair [{idx1}, {idx2}]...", end='')
        
        # In real code, you would:
        # 1. Load images
        # if image_paths:
        #     img1 = load_image(image_paths[idx1])
        #     img2 = load_image(image_paths[idx2])
        # else:
        #     # Use other method to get images
        #     pass
        
        # 2. Run feature matcher (e.g., LoFTR, SIFT, etc.)
        # matches = run_loftr_matcher(img1, img2)
        
        # 3. Filter matches
        # good_matches = filter_matches(matches, threshold=0.5)
        
        # Simulate finding matches
        num_matches = np.random.randint(20, 100)
        all_matches.append({
            'image_index1': idx1,
            'image_index2': idx2,
            'num_matches': num_matches
        })
        
        print(f" found {num_matches} matches")
    
    print(f"\n✓ Total correspondences found: {sum(m['num_matches'] for m in all_matches)}")
    print(f"✓ Average per pair: {np.mean([m['num_matches'] for m in all_matches]):.1f}")
    
    # These correspondences would then be added to the problem file
    print("\n💡 Next steps:")
    print("  1. Convert matches to image_correspondences format")
    print("  2. Add to problem file")
    print("  3. Run pose optimization")


def performance_comparison():
    """
    Show performance comparison for different dataset sizes
    """
    print("\n" + "="*60)
    print("PERFORMANCE COMPARISON")
    print("="*60)
    
    print("\n{:>10} | {:>15} | {:>15} | {:>10}".format(
        "N Images", "All Pairs", "Overlaps Only", "Speedup"
    ))
    print("-" * 60)
    
    for n in [10, 20, 50, 100, 200]:
        all_pairs = n * (n - 1) // 2
        
        # Assume each image overlaps with ~5 neighbors on average
        overlaps_only = n * 5 // 2  # Divide by 2 to avoid double counting
        
        speedup = all_pairs / overlaps_only if overlaps_only > 0 else float('inf')
        
        print("{:>10} | {:>15,} | {:>15,} | {:>9.1f}x".format(
            n, all_pairs, overlaps_only, speedup
        ))
    
    print("\nNote: Assumes each image overlaps with ~5 neighbors (typical for aerial surveys)")


if __name__ == "__main__":
    print("="*60)
    print("OVERLAPPING PAIRS OPTIMIZATION EXAMPLE")
    print("="*60)
    
    # Example 1: Compare with/without overlapping pairs
    num_images = 20
    without = example_without_overlapping_pairs(num_images)
    
    # This would use an existing problem file
    # For demo, we'll show the concept
    print(f"\nWith overlapping_pairs - {num_images} images:")
    print(f"  Pairs to match: ~{num_images * 5 // 2} (assuming 5 neighbors each)")
    print(f"  Reduction: ~{num_images * 5 // 2} vs {without} (all pairs)")
    print(f"  Speedup: ~{without / (num_images * 5 // 2):.1f}x faster")
    
    # Example 2: Compute overlaps from positions
    compute_and_save_overlaps_example()
    
    # Example 3: Feature matching workflow
    matching_workflow_example()
    
    # Example 4: Performance comparison
    performance_comparison()
    
    print("\n" + "="*60)
    print("KEY TAKEAWAYS")
    print("="*60)
    print("""
1. Overlapping pairs drastically reduce matching workload
2. For 100 images: 4,950 pairs → ~250 pairs (20x speedup!)
3. Compute from GPS/poses or use flight plan data
4. Store in problem file for reproducibility
5. Essential for large-scale surveys (>50 images)
    """)

