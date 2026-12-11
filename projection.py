import numpy as np
from camera_model import build_camera_matrix, project_points

def get_camera_extrinsics(position_utm, rotation_matrix):
    """
    Given camera UTM position and rotation matrix (world-to-camera),
    return (R_wc, t_wc) for projection.
    """
    R_wc = rotation_matrix
    t_wc = position_utm
    return R_wc, t_wc


def project_and_filter_visible(points_utm, camera_poses, K, image_width, image_height):
    """
    For each camera pose, project terrain points and return indices and image coordinates of visible points.
    camera_poses: list of dicts with 'position_utm' and 'rotation_matrix'
    points_utm: (N, 3) array
    K: (3, 3) camera intrinsics
    image_width, image_height: in pixels
    Returns: list of dicts, each with 'visible_indices' and 'image_points'
    """
    results = []
    for pose in camera_poses:
        R_wc, t_wc = get_camera_extrinsics(pose['position_utm'], pose['rotation_matrix'])
        # Transform points to camera coordinates: X_cam = R * (X_world - t)
        X_cam = (R_wc @ (points_utm.T - t_wc.reshape(3,1))).T
        # Only keep points in front of camera
        in_front = X_cam[:, 2] > 0
        X_cam_front = X_cam[in_front]
        idx_front = np.where(in_front)[0]
        # Project to image
        X_proj = (K @ X_cam_front.T).T
        x = X_proj[:, 0] / X_proj[:, 2]
        y = X_proj[:, 1] / X_proj[:, 2]
        # Check if within image bounds
        in_image = (x >= 0) & (x < image_width) & (y >= 0) & (y < image_height)
        visible_indices = idx_front[in_image]
        image_points = np.stack([x[in_image], y[in_image]], axis=1)
        results.append({
            'visible_indices': visible_indices,
            'image_points': image_points
        })
    return results


if __name__ == "__main__":
    # Example usage (requires camera_poses, points_utm, K, image size)
    pass 