import numpy as np
import cv2
import matplotlib.pyplot as plt
from camera_model import build_camera_matrix

def decompose_homographies(homographies, K):
    """
    Decompose homographies to get relative rotations and translations.
    Returns: list of (R, t) relative to the first camera.
    Handles both 3- and 4-return-value versions of cv2.decomposeHomographyMat.
    """
    poses = [(np.eye(3), np.zeros(3))]  # First camera at origin
    for H in homographies:
        if H is None:
            poses.append((None, None))
            continue
        result = cv2.decomposeHomographyMat(H, K)
        if len(result) == 3:
            Rs, ts, _ = result
        else:
            _, Rs, ts, _ = result
        R = Rs[0]
        t = ts[0].flatten()
        poses.append((R, t))
    return poses


def get_image_corners(image_width, image_height):
    """
    Returns 5 corners in pixel coordinates: (top-left, top-right, bottom-right, bottom-left, top-left)
    """
    return np.array([
        [0, 0],
        [image_width-1, 0],
        [image_width-1, image_height-1],
        [0, image_height-1],
        [0,0]
    ], dtype=float)


def cast_corners_to_plane(K, R, t, corners_px, plane_z):
    """
    Project image corners onto a plane z=plane_z in UTM coordinates.
    Returns: (4, 3) array of 3D points on the plane.
    """
    Kinv = np.linalg.inv(K)
    pts_3d = []
    for corner in corners_px:
        x, y = corner
        ray_cam = Kinv @ np.array([x, y, 1.0])
        # Do NOT normalize the ray direction!
        ray_world = R.T @ ray_cam
        cam_center = t
        # Intersect with plane z=plane_z (UTM altitude)
        if ray_world[2] == 0:
            pts_3d.append(cam_center)
            continue
        s = (plane_z - cam_center[2]) / ray_world[2]
        pt = cam_center + s * ray_world
        pts_3d.append(pt)
    return np.array(pts_3d)


def plot_footprints(true_positions, true_footprints, recon_positions, recon_footprints):
    """
    Plot plan view of true and reconstructed camera positions and footprints in UTM.
    """
    plt.figure(figsize=(10, 8))
    for fp in true_footprints:
        plt.plot(fp[:,0], fp[:,1], 'g-', label='True footprint' if 'True footprint' not in plt.gca().get_legend_handles_labels()[1] else "")
    plt.plot(true_positions[:,0], true_positions[:,1], 'go', label='True camera')
    for fp in recon_footprints:
        plt.plot(fp[:,0], fp[:,1], 'r--', label='Reconstructed footprint' if 'Reconstructed footprint' not in plt.gca().get_legend_handles_labels()[1] else "")
    plt.plot(recon_positions[:,0], recon_positions[:,1], 'ro', label='Reconstructed camera')
    plt.xlabel('UTM Easting (m)')
    plt.ylabel('UTM Northing (m)')
    plt.legend()
    plt.title('Camera Positions and Image Footprints (UTM)')
    plt.axis('equal')
    plt.show()


if __name__ == "__main__":
    # Example usage (requires homographies, K, image size, mean plane_z, etc.)
    pass 