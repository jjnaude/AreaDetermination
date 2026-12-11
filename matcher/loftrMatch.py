import time
import json
import os
import argparse
from pathlib import Path
from datetime import datetime
from torchvision.io import read_image, ImageReadMode
import torch
import kornia as K
import kornia.feature as KF
import cv2
import numpy as np
from shapely.geometry import Polygon, Point

# Initialize CUDA and matcher
torch.set_default_device('cuda')
matcher = KF.LoFTR(pretrained="outdoor")
TARGET_SIZE = 528


def alignImages(img0, img1):
    """
    Find correspondences between two images using LoFTR and RANSAC filtering.
    
    Args:
        img0: First image tensor (grayscale, float32, 0-1 range)
        img1: Second image tensor (grayscale, float32, 0-1 range)
    
    Returns:
        pts0: Matched keypoints in first image (Nx2 array)
        pts1: Matched keypoints in second image (Nx2 array)
    """
    img0_height, img0_width = img0.shape[1], img0.shape[2]
    img1_height, img1_width = img1.shape[1], img1.shape[2]
    img0_ratio = min(img0_height, img0_width) / TARGET_SIZE
    img1_ratio = min(img1_height, img1_width) / TARGET_SIZE
    
    # Resize images to have shortest side of TARGET_SIZE
    img0_resized = K.geometry.resize(img0, TARGET_SIZE, antialias=True, align_corners=False).unsqueeze(0)
    img1_resized = K.geometry.resize(img1, TARGET_SIZE, antialias=True, align_corners=False).unsqueeze(0)
    
    input_dict = {
        "image0": img0_resized,
        "image1": img1_resized
    }
    
    with torch.inference_mode():
        correspondences = matcher(input_dict)
    
    # Convert to original coordinate system
    mkpts0 = (correspondences["keypoints0"].cpu().numpy() + 0.5) * img0_ratio - 0.5
    mkpts1 = (correspondences["keypoints1"].cpu().numpy() + 0.5) * img1_ratio - 0.5
    
    # Filter with RANSAC using fundamental matrix
    if len(mkpts0) < 8:
        # Need at least 8 points for fundamental matrix
        return mkpts0, mkpts1
    
    _, inliers = cv2.findFundamentalMat(
        mkpts0, mkpts1, 
        cv2.USAC_MAGSAC, 
        max(img0_ratio, img1_ratio), 
        0.999, 
        100000
    )
    
    if inliers is not None:
        inliers = inliers.squeeze() > 0
        pts0 = mkpts0[inliers, :]
        pts1 = mkpts1[inliers, :]
    else:
        pts0 = mkpts0
        pts1 = mkpts1
    
    return pts0, pts1


def load_image(image_path):
    """
    Load an image from disk as a grayscale tensor.
    
    Args:
        image_path: Path to image file
    
    Returns:
        Image tensor (1xHxW, float32, 0-1 range)
    """
    img = read_image(
        str(image_path), 
        mode=ImageReadMode.GRAY, 
        apply_exif_orientation=True
    ).to('cuda', dtype=torch.float32) / 255.0
    return img


def process_image_pair(img_path1, img_path2, idx1, idx2):
    """
    Process a pair of images to find correspondences.
    
    Args:
        img_path1: Path to first image
        img_path2: Path to second image
        idx1: Index of first image in problem
        idx2: Index of second image in problem
    
    Returns:
        List of correspondence dictionaries
    """
    print(f"  Processing pair ({idx1}, {idx2}): {Path(img_path1).name} <-> {Path(img_path2).name}")
    
    # Load images
    img1 = load_image(img_path1)
    img2 = load_image(img_path2)
    
    # Find correspondences
    pts1, pts2 = alignImages(img1, img2)
    
    # Convert to correspondence format
    correspondences = []
    for i in range(len(pts1)):
        corr = {
            "image_index1": int(idx1),
            "pixel1": [float(pts1[i, 0]), float(pts1[i, 1])],
            "image_index2": int(idx2),
            "pixel2": [float(pts2[i, 0]), float(pts2[i, 1])]
        }
        correspondences.append(corr)
    
    print(f"    Found {len(correspondences)} correspondences")
    return correspondences


def main():
    parser = argparse.ArgumentParser(
        description="Generate image correspondences using LoFTR matcher"
    )
    parser.add_argument(
        "input_path",
        type=str,
        help="Path to input JSON problem file"
    )
    parser.add_argument(
        "image_dir",
        type=str,
        help="Directory containing the images"
    )
    parser.add_argument(
        "--output_path",
        type=str,
        default=None,
        help="Path to output JSON file (default: overwrite input)"
    )
    
    args = parser.parse_args()
    
    # Set output path
    output_path = args.output_path if args.output_path else args.input_path
    
    # Load input JSON
    print(f"Loading problem from: {args.input_path}")
    with open(args.input_path, 'r') as f:
        problem_data = json.load(f)
    
    # Validate required fields
    if 'image_paths' not in problem_data or problem_data['image_paths'] is None:
        raise ValueError("Input JSON must contain 'image_paths' field")
    
    if 'overlapping_pairs' not in problem_data or problem_data['overlapping_pairs'] is None:
        raise ValueError("Input JSON must contain 'overlapping_pairs' field")
    
    image_paths = problem_data['image_paths']
    overlapping_pairs = problem_data['overlapping_pairs']
    image_dir = Path(args.image_dir)
    
    # Validate image directory
    if not image_dir.exists():
        raise ValueError(f"Image directory does not exist: {image_dir}")
    
    print(f"Image directory: {image_dir}")
    print(f"Number of images: {len(image_paths)}")
    print(f"Number of overlapping pairs to process: {len(overlapping_pairs)}")
    
    # Process each overlapping pair
    all_correspondences = []
    
    for pair_idx, (idx1, idx2) in enumerate(overlapping_pairs):
        print(f"\nPair {pair_idx + 1}/{len(overlapping_pairs)}")
        
        # Validate indices
        if idx1 < 0 or idx1 >= len(image_paths):
            print(f"  WARNING: Invalid index {idx1}, skipping pair")
            continue
        if idx2 < 0 or idx2 >= len(image_paths):
            print(f"  WARNING: Invalid index {idx2}, skipping pair")
            continue
        
        # Get image paths
        rel_path1 = image_paths[idx1]
        rel_path2 = image_paths[idx2]
        
        # Resolve full paths
        img_path1 = image_dir / rel_path1
        img_path2 = image_dir / rel_path2
        
        # Check if images exist
        if not img_path1.exists():
            print(f"  WARNING: Image not found: {img_path1}, skipping pair")
            continue
        if not img_path2.exists():
            print(f"  WARNING: Image not found: {img_path2}, skipping pair")
            continue
        
        # Process the pair
        try:
            correspondences = process_image_pair(img_path1, img_path2, idx1, idx2)
            all_correspondences.extend(correspondences)
        except Exception as e:
            print(f"  ERROR processing pair: {e}")
            continue
    
    # Add correspondences to problem data
    print(f"\n{'='*60}")
    print(f"Total correspondences found: {len(all_correspondences)}")
    
    # Merge with existing correspondences if any
    existing_correspondences = problem_data.get('image_correspondences', [])
    if existing_correspondences:
        print(f"Existing correspondences: {len(existing_correspondences)}")
        print(f"Adding {len(all_correspondences)} new correspondences")
        all_correspondences = existing_correspondences + all_correspondences
    
    problem_data['image_correspondences'] = all_correspondences
    
    # Update metadata
    if 'metadata' not in problem_data:
        problem_data['metadata'] = {}
    
    problem_data['metadata']['last_modified'] = datetime.now().isoformat()
    problem_data['metadata']['num_image_correspondences'] = len(all_correspondences)
    
    # Write output
    print(f"Writing results to: {output_path}")
    with open(output_path, 'w') as f:
        json.dump(problem_data, f, indent=2)
    
    print(f"\nDone! Processed {len(overlapping_pairs)} pairs, found {len(all_correspondences)} total correspondences")


if __name__ == "__main__":
    main()
