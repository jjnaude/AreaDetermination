import numpy as np
import cv2

def find_shared_points(vis1, vis2):
    """
    Given two dicts from project_and_filter_visible, find indices and image coordinates of shared points.
    Returns: pts1, pts2 (Nx2 arrays of image coordinates)
    """
    idx1 = vis1['visible_indices']
    idx2 = vis2['visible_indices']
    shared, idx1_pos, idx2_pos = np.intersect1d(idx1, idx2, return_indices=True)
    pts1 = vis1['image_points'][idx1_pos]
    pts2 = vis2['image_points'][idx2_pos]
    return pts1, pts2


def estimate_homography_and_fundamental(pts1, pts2):
    """
    Estimate homography and fundamental matrix between two sets of points.
    Returns: H, mask_H, F, mask_F
    """
    H, mask_H = cv2.findHomography(pts1, pts2, method=cv2.RHO)
    F, mask_F = cv2.findFundamentalMat(pts1, pts2, method=cv2.FM_RANSAC, ransacReprojThreshold=1)
    return H, mask_H, F, mask_F


def process_all_pairs(visible_list):
    """
    For each adjacent pair in visible_list, find correspondences and estimate H, F.
    Returns: list of dicts with 'pts1', 'pts2', 'H', 'mask_H', 'F', 'mask_F'
    """
    results = []
    for i in range(len(visible_list) - 1):
        vis1 = visible_list[i]
        vis2 = visible_list[i+1]
        pts1, pts2 = find_shared_points(vis1, vis2)
        pts1_=pts1
        pts1=np.array(pts1+0.5, dtype=np.int16)
        pts2=np.array(pts2+0.5, dtype=np.int16)
        if len(pts1) >= 8:  # Minimum for F estimation
            H, mask_H, F, mask_F = estimate_homography_and_fundamental(pts1, pts2)
        else:
            H, mask_H, F, mask_F = None, None, None, None
        results.append({
            'pts1': pts1,
            'pts2': pts2,
            'H': H,
            'mask_H': mask_H,
            'F': F,
            'mask_F': mask_F
        })
    return results


if __name__ == "__main__":
    # Example usage (requires visible_list from projection.py)
    pass 