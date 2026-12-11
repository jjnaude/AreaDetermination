import os
import numpy as np
from scipy.spatial.transform import Rotation as R
from dotenv import load_dotenv
import utm

# Load .env file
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
orientations = []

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
    down_rotation = R.from_euler('zy', [90, 180], degrees=True)
    rot = down_rotation * R.from_euler('xyz', [roll, pitch, yaw], degrees=True)
    orientations.append(rot)

# Combine into 6DOF poses
poses = []
for pos, rot in zip(positions, orientations):
    pose = {
        'position_utm': np.array(pos),
        'rotation_matrix': rot.as_matrix(),
        'roll_pitch_yaw_deg': rot.as_euler('xyz', degrees=True),
        'utm_zone': (zone_number, zone_letter)
    }
    poses.append(pose)

