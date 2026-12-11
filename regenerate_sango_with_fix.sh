#!/bin/bash
# Regenerate Sango survey with fixed rotation conversion

echo "Regenerating Sango survey with corrected rotation..."

python convert_6dof_csv_to_problem.py \
    viewer-vite/viewer/public/6DOF.csv \
    --output problems/sango_survey_fixed.json \
    --name "sango_survey_fixed" \
    --image-dir "viewer-vite/viewer/public/images"

echo ""
echo "Now test the optimization:"
echo "  python -c \"from solve_problem import solve_problem; solve_problem('problems/sango_survey_fixed.json', lr=0.001, pose_position_weight=10.0, max_iters=1000)\""

