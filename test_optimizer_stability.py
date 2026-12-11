"""
Test script to demonstrate optimizer stability improvements.

This script shows that you can now safely re-run the optimizer on an already-optimized
solution without it diverging, even with large learning rates.
"""

import torch
from solve_problem import solve_problem

def test_stability():
    """
    Test optimizer stability by running it twice on the same problem.
    
    The first run optimizes from the initial guess.
    The second run re-optimizes from the first run's solution.
    
    With the new stability features, the second run should:
    1. Not diverge dramatically
    2. Either improve or maintain the solution quality
    3. Complete successfully
    """
    
    problem_file = "viewer-vite/viewer/public/sango_survey.json"
    
    print("="*80)
    print("OPTIMIZER STABILITY TEST")
    print("="*80)
    print("\nThis test demonstrates the new stability features:")
    print("  1. Learning rate warmup")
    print("  2. Adaptive backtracking")
    print("  3. Best checkpoint tracking")
    print("\n" + "="*80)
    
    # First optimization run
    print("\n### FIRST RUN: Optimize from initial guess ###\n")
    results1 = solve_problem(
        problem_file=problem_file,
        optimiser_type='adam',
        lr=1.0,  # Large learning rate
        pose_position_weight=0.0,
        pose_orientation_weight=0.0,
        ground_corr_weight=1.0,
        img_corr_weight=100.0,
        constant_velocity_weight=0.0,
        max_iters=500,
        min_lr=1e-6,
        show_visualization=False,
        save_results=True,
        save_per_camera_results=False,
        # Stability features enabled by default
        use_warmup=True,
        warmup_iters=10,
        warmup_start_lr=1e-6,
        use_backtracking=True,
        backtrack_threshold=1.1,
        backtrack_lr_factor=0.5
    )
    
    first_run_loss = results1['losses'][0].item() if torch.is_tensor(results1['losses'][0]) else results1['losses'][0]
    print(f"\n### First run final loss: {first_run_loss:.6f} ###\n")
    
    # Second optimization run (re-optimize from first run's solution)
    print("\n" + "="*80)
    print("### SECOND RUN: Re-optimize from first run's solution ###")
    print("="*80)
    print("\nThis simulates running the optimizer repeatedly on the same problem.")
    print("Without stability features, this would cause dramatic divergence.\n")
    
    results2 = solve_problem(
        problem_file=problem_file,
        optimiser_type='adam',
        lr=1.0,  # Same large learning rate
        pose_position_weight=0.0,
        pose_orientation_weight=0.0,
        ground_corr_weight=1.0,
        img_corr_weight=100.0,
        constant_velocity_weight=0.0,
        max_iters=500,
        min_lr=1e-6,
        show_visualization=False,
        save_results=True,
        save_per_camera_results=False,
        # Stability features enabled
        use_warmup=True,
        warmup_iters=10,
        warmup_start_lr=1e-6,
        use_backtracking=True,
        backtrack_threshold=1.1,
        backtrack_lr_factor=0.5
    )
    
    second_run_loss = results2['losses'][0].item() if torch.is_tensor(results2['losses'][0]) else results2['losses'][0]
    print(f"\n### Second run final loss: {second_run_loss:.6f} ###\n")
    
    # Analysis
    print("\n" + "="*80)
    print("STABILITY ANALYSIS")
    print("="*80)
    
    loss_change = second_run_loss - first_run_loss
    loss_ratio = second_run_loss / first_run_loss if first_run_loss > 0 else float('inf')
    
    print(f"\nFirst run loss:  {first_run_loss:.6f}")
    print(f"Second run loss: {second_run_loss:.6f}")
    print(f"Change:          {loss_change:+.6f}")
    print(f"Ratio:           {loss_ratio:.4f}x")
    
    # Success criteria
    print("\n" + "-"*80)
    print("SUCCESS CRITERIA:")
    print("-"*80)
    
    # Check if loss didn't explode
    if loss_ratio < 2.0:
        print("✅ PASS: Loss didn't explode (ratio < 2.0x)")
    else:
        print(f"❌ FAIL: Loss exploded ({loss_ratio:.2f}x increase)")
    
    # Check if loss is reasonable
    if second_run_loss < first_run_loss * 1.5:
        print("✅ PASS: Second run maintained solution quality (< 1.5x worse)")
    else:
        print(f"❌ FAIL: Solution degraded significantly ({loss_ratio:.2f}x)")
    
    # Check if we improved or stayed close
    if loss_change <= first_run_loss * 0.1:
        print("✅ PASS: Second run improved or maintained quality (≤ 10% increase)")
        if loss_change < 0:
            print(f"   (Actually improved by {abs(loss_change):.6f}!)")
    else:
        print(f"❌ FAIL: Loss increased by more than 10%")
    
    print("\n" + "="*80)
    print("TEST COMPLETE")
    print("="*80)
    
    return results1, results2

def test_without_stability_features():
    """
    Test what happens without stability features (for comparison).
    
    WARNING: This will likely show dramatic divergence!
    """
    
    problem_file = "viewer-vite/viewer/public/sango_survey.json"
    
    print("\n" + "="*80)
    print("COMPARISON TEST: WITHOUT STABILITY FEATURES")
    print("="*80)
    print("\nWARNING: This will likely show dramatic divergence!\n")
    
    # First optimization run (same as before)
    print("\n### FIRST RUN: Optimize from initial guess (stability ON) ###\n")
    results1 = solve_problem(
        problem_file=problem_file,
        optimiser_type='adam',
        lr=1.0,
        pose_position_weight=0.0,
        pose_orientation_weight=0.0,
        ground_corr_weight=1.0,
        img_corr_weight=100.0,
        constant_velocity_weight=0.0,
        max_iters=500,
        min_lr=1e-6,
        show_visualization=False,
        save_results=True,
        save_per_camera_results=False,
        use_warmup=True,
        use_backtracking=True
    )
    
    first_run_loss = results1['losses'][0].item() if torch.is_tensor(results1['losses'][0]) else results1['losses'][0]
    print(f"\n### First run final loss: {first_run_loss:.6f} ###\n")
    
    # Second run WITHOUT stability features
    print("\n### SECOND RUN: Re-optimize WITHOUT stability features ###\n")
    results2 = solve_problem(
        problem_file=problem_file,
        optimiser_type='adam',
        lr=1.0,  # Same large learning rate
        pose_position_weight=0.0,
        pose_orientation_weight=0.0,
        ground_corr_weight=1.0,
        img_corr_weight=100.0,
        constant_velocity_weight=0.0,
        max_iters=100,  # Shorter run to avoid wasting time
        min_lr=1e-6,
        show_visualization=False,
        save_results=False,  # Don't save the bad result
        save_per_camera_results=False,
        # Disable stability features
        use_warmup=False,
        use_backtracking=False
    )
    
    second_run_loss = results2['losses'][0].item() if torch.is_tensor(results2['losses'][0]) else results2['losses'][0]
    print(f"\n### Second run final loss: {second_run_loss:.6f} ###\n")
    
    # Analysis
    print("\n" + "="*80)
    print("COMPARISON RESULTS")
    print("="*80)
    
    loss_ratio = second_run_loss / first_run_loss if first_run_loss > 0 else float('inf')
    
    print(f"\nFirst run loss (with stability):     {first_run_loss:.6f}")
    print(f"Second run loss (without stability): {second_run_loss:.6f}")
    print(f"Divergence ratio:                     {loss_ratio:.2f}x")
    
    if loss_ratio > 10:
        print(f"\n❌ SEVERE DIVERGENCE: Loss increased by {loss_ratio:.2f}x!")
        print("   This demonstrates why stability features are important.")
    elif loss_ratio > 2:
        print(f"\n⚠️  MODERATE DIVERGENCE: Loss increased by {loss_ratio:.2f}x")
    else:
        print(f"\n✅ No significant divergence (got lucky or LR is well-tuned)")

if __name__ == "__main__":
    import sys
    
    # Run main stability test
    results1, results2 = test_stability()
    
    # Optionally run comparison test
    if "--compare" in sys.argv:
        print("\n\n")
        test_without_stability_features()
    else:
        print("\n" + "="*80)
        print("Tip: Run with --compare to see what happens WITHOUT stability features")
        print("="*80)




