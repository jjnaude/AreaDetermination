"""
Example: Iterative Optimization with Unified Format

This script demonstrates how to run multiple optimization passes on the same
problem file, with each pass building on the previous results.
"""

from solve_problem import solve_problem
from problem_format import extract_optimization_summary

# Problem file path
problem_file = "problems/test_problem.json"

print("="*80)
print("ITERATIVE OPTIMIZATION EXAMPLE")
print("="*80)

# First optimization: Coarse optimization with high learning rate
print("\n" + "="*80)
print("PASS 1: Coarse Optimization")
print("="*80)
result1 = solve_problem(
    problem_file=problem_file,
    optimiser_type='adam',
    lr=0.02,  # Higher learning rate for faster convergence
    pose_position_weight=1.0,
    pose_orientation_weight=1.0,
    ground_corr_weight=1.0,
    img_corr_weight=100000.0,  # Lower image weight initially
    constant_velocity_weight=500.0,
    max_iters=5000,
    show_visualization=False,
    save_results=True,
    save_per_camera_results=False
)

# Second optimization: Refinement with lower learning rate and higher image weight
print("\n" + "="*80)
print("PASS 2: Fine-tuning Refinement")
print("="*80)
result2 = solve_problem(
    problem_file=problem_file,
    optimiser_type='adam',
    lr=0.005,  # Lower learning rate for refinement
    pose_position_weight=1.0,
    pose_orientation_weight=1.0,
    ground_corr_weight=1.0,
    img_corr_weight=1000000.0,  # Higher image weight for accuracy
    constant_velocity_weight=1000.0,
    max_iters=5000,
    show_visualization=False,
    save_results=True,
    save_per_camera_results=False
)

# Third optimization: Final polish
print("\n" + "="*80)
print("PASS 3: Final Polish")
print("="*80)
result3 = solve_problem(
    problem_file=problem_file,
    optimiser_type='lbfgs',  # Switch to L-BFGS for final refinement
    lr=0.1,
    pose_position_weight=1.0,
    pose_orientation_weight=1.0,
    ground_corr_weight=1.0,
    img_corr_weight=1000000.0,
    constant_velocity_weight=1000.0,
    max_iters=500,
    show_visualization=True,  # Show final result
    save_results=True,
    save_per_camera_results=True  # Generate detailed analysis
)

# Print optimization summary
print("\n" + "="*80)
print("OPTIMIZATION SUMMARY")
print("="*80)

summary = extract_optimization_summary(problem_file)

print(f"\nTotal optimization runs: {summary['num_optimizations']}")

if summary['best_run'] is not None:
    best = summary['best_run']
    latest = summary['latest_run']
    
    print(f"\nBest run (lowest total loss):")
    print(f"  Index: {summary['best_run_index']}")
    print(f"  Total loss: {best['losses']['total']:.6f}")
    if 'metrics' in best:
        print(f"  Position error (median): {best['metrics']['position_errors']['median']:.3f} m")
        print(f"  IoU with ground truth: {best['metrics']['footprint_analysis']['iou']:.4f}")
    
    print(f"\nLatest run:")
    print(f"  Total loss: {latest['losses']['total']:.6f}")
    if 'metrics' in latest:
        print(f"  Position error (median): {latest['metrics']['position_errors']['median']:.3f} m")
        print(f"  IoU with ground truth: {latest['metrics']['footprint_analysis']['iou']:.4f}")
    
    print(f"\nTotal improvement:")
    print(f"  Loss reduction: {summary['improvement']['total_loss']:.6f}")
    print(f"  Over {summary['improvement']['num_runs']} runs")

print("\n" + "="*80)
print("ITERATIVE OPTIMIZATION COMPLETE")
print("="*80)
print(f"\nFinal optimized poses saved to: {problem_file}")
print("The problem file now contains the complete optimization history.")
print("You can continue optimizing by running solve_problem again on the same file!")

