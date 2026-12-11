import os
import numpy as np
import torch
from scipy.spatial.transform import Rotation as R
from dotenv import load_dotenv
import utm

def generate_test_poses():
    load_dotenv()
    # Read parameters from .env
    START_LAT = float(os.getenv('START_LAT'))
    START_LON = float(os.getenv('START_LON'))
    START_ALT = float(os.getenv('START_ALT'))
    BEARING_DEG = float(os.getenv('BEARING_DEG'))
    SPEED_MPS = float(os.getenv('SPEED_MPS'))
    CAPTURE_INTERVAL_S = float(os.getenv('CAPTURE_INTERVAL_S'))
    NUM_CAPTURES = int(os.getenv('NUM_CAPTURES'))
    ROLL_MEAN = float(os.getenv('ROLL_MEAN'))
    ROLL_STD = float(os.getenv('ROLL_STD'))
    PITCH_MEAN = float(os.getenv('PITCH_MEAN'))
    PITCH_STD = float(os.getenv('PITCH_STD'))
    YAW_MEAN = float(os.getenv('YAW_MEAN'))
    YAW_STD = float(os.getenv('YAW_STD'))

    # Convert start lat/lon to UTM
    start_e, start_n, zone_number, zone_letter = utm.from_latlon(START_LAT, START_LON)

    positions = []
    axis_angles = []

    for i in range(NUM_CAPTURES):
        # Distance traveled so far
        distance = SPEED_MPS * CAPTURE_INTERVAL_S * i
        # Calculate delta easting and northing
        theta = np.deg2rad(BEARING_DEG)  # UTM: 0 deg is north, bearing is from north clockwise
        de = distance * np.sin(theta)
        dn = distance * np.cos(theta)
        e = start_e + de
        n = start_n + dn
        alt = START_ALT
        positions.append([e, n, alt])
        # Sample roll, pitch, yaw
        if i == 0:
            roll = 0
            pitch = 0
            yaw = 0
        else:
            roll = np.random.normal(ROLL_MEAN, ROLL_STD)
            pitch = np.random.normal(PITCH_MEAN, PITCH_STD)
            yaw = np.random.normal(YAW_MEAN, YAW_STD)
        # Ensure default orientation is nadir (straight down)
        down_rotation = R.from_euler('zy', [90, 135], degrees=True)
        rot = down_rotation * R.from_euler('xyz', [roll, pitch, yaw], degrees=True)
        # Convert to axis-angle
        axis_angle = rot.as_rotvec()  # shape (3,)
        axis_angles.append(axis_angle)
        if i == 0:
            # Print the camera's forward (z) axis in world coordinates for the first pose
            z_axis = rot.apply([0, 0, 1])
            print(f"[DEBUG] Camera 0 world z-axis (should point down): {z_axis}")

    # Combine into [N, 6] tensor
    poses = np.hstack([np.array(positions), np.array(axis_angles)])  # [N, 6]
    poses_tensor = torch.tensor(poses, dtype=torch.float32)
    return poses_tensor

def generate_nominal_poses():
    """Generate nominal poses without roll/pitch/yaw noise for use as initial guesses"""
    load_dotenv()
    # Read parameters from .env
    START_LAT = float(os.getenv('START_LAT'))
    START_LON = float(os.getenv('START_LON'))
    START_ALT = float(os.getenv('START_ALT'))
    BEARING_DEG = float(os.getenv('BEARING_DEG'))
    SPEED_MPS = float(os.getenv('SPEED_MPS'))
    CAPTURE_INTERVAL_S = float(os.getenv('CAPTURE_INTERVAL_S'))
    NUM_CAPTURES = int(os.getenv('NUM_CAPTURES'))

    # Convert start lat/lon to UTM
    start_e, start_n, zone_number, zone_letter = utm.from_latlon(START_LAT, START_LON)

    positions = []
    axis_angles = []

    for i in range(NUM_CAPTURES):
        # Distance traveled so far
        distance = SPEED_MPS * CAPTURE_INTERVAL_S * i
        # Calculate delta easting and northing
        theta = np.deg2rad(BEARING_DEG)  # UTM: 0 deg is north, bearing is from north clockwise
        de = distance * np.sin(theta)
        dn = distance * np.cos(theta)
        e = start_e + de
        n = start_n + dn
        alt = START_ALT
        positions.append([e, n, alt])
        
        # Nominal orientation: just the down rotation, no noise
        down_rotation = R.from_euler('zy', [90, 135], degrees=True)
        # Convert to axis-angle
        axis_angle = down_rotation.as_rotvec()  # shape (3,)
        axis_angles.append(axis_angle)

    # Combine into [N, 6] tensor
    poses = np.hstack([np.array(positions), np.array(axis_angles)])  # [N, 6]
    poses_tensor = torch.tensor(poses, dtype=torch.float32)
    return poses_tensor

if __name__ == "__main__":
    poses = generate_test_poses()
    print("Generated poses tensor (N, 6):\n", poses) 