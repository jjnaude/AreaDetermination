import os
import numpy as np
from dotenv import load_dotenv

load_dotenv()

# Read camera intrinsics from .env
FOCAL_LENGTH_MM = float(os.getenv('FOCAL_LENGTH_MM'))
SENSOR_WIDTH_MM = float(os.getenv('SENSOR_WIDTH_MM'))
SENSOR_HEIGHT_MM = float(os.getenv('SENSOR_HEIGHT_MM'))
IMAGE_WIDTH_PX = int(os.getenv('IMAGE_WIDTH'))
IMAGE_HEIGHT_PX = int(os.getenv('IMAGE_HEIGHT'))


def build_camera_matrix():
    """
    Returns the camera intrinsic matrix K.
    """
    # Pixel size in mm
    px_size_x = SENSOR_WIDTH_MM / IMAGE_WIDTH_PX
    px_size_y = SENSOR_HEIGHT_MM / IMAGE_HEIGHT_PX
    # Focal length in pixels
    fx = FOCAL_LENGTH_MM / px_size_x
    fy = FOCAL_LENGTH_MM / px_size_y
    cx = IMAGE_WIDTH_PX / 2.0
    cy = IMAGE_HEIGHT_PX / 2.0
    K = np.array([
        [fx, 0, cx],
        [0, fy, cy],
        [0, 0, 1]
    ])
    return K


def project_points(points_3d, K, R_wc, t_wc):
    """
    Projects 3D world points to 2D image points.
    points_3d: (N, 3) array in world coordinates (ECEF or local)
    K: (3, 3) camera intrinsic matrix
    R_wc: (3, 3) world-to-camera rotation matrix
    t_wc: (3,) world-to-camera translation vector
    Returns: (N, 2) array of image points (pixels)
    """
    # Transform points to camera coordinates: X_cam = R * (X_world - t)
    X_cam = (R_wc @ (points_3d.T - t_wc.reshape(3,1))).T
    # Project to image
    X_proj = (K @ X_cam.T).T
    # Normalize
    x = X_proj[:, 0] / X_proj[:, 2]
    y = X_proj[:, 1] / X_proj[:, 2]
    return np.stack([x, y], axis=1)


if __name__ == "__main__":
    # Example usage
    K = build_camera_matrix()
    print("Camera matrix K:\n", K)
    # Example: project a point 10m in front of the camera
    R_wc = np.eye(3)
    t_wc = np.zeros(3)
    points_3d = np.array([[0, 0, 10]])
    img_pts = project_points(points_3d, K, R_wc, t_wc)
    print("Projected point:", img_pts) 