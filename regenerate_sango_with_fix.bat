@echo off
REM Regenerate Sango survey with fixed rotation conversion (single camera for debugging)

echo Regenerating Sango survey with corrected rotation (1 camera for debugging)...

python convert_6dof_csv_to_problem.py viewer-vite/viewer/public/6DOF.csv --output problems/sango_survey.json --name "sango_survey" --image-dir "viewer-vite/viewer/public/images" --num-cameras 1

echo.
echo Now test the optimization:
echo   python -c "from solve_problem import solve_problem; solve_problem('problems/sango_survey.json', lr=0.001, pose_position_weight=10.0, max_iters=1000)"

