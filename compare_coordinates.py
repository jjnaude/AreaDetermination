#!/usr/bin/env python3
"""
Compare coordinates from 6DOF.csv (GPS) and sango_survey_gt.json (optimized poses)
"""

import json
import csv
import matplotlib.pyplot as plt
from pyproj import Transformer

# Read first 5 lines from 6DOF.csv
csv_file = 'viewer-vite/viewer/public/6DOF.csv'
gps_coords = []

with open(csv_file, 'r') as f:
    reader = csv.reader(f)
    for i, row in enumerate(reader):
        if i >= 5:  # Only first 5 lines
            break
        # Parse: filename, lon, lat, alt, ...
        parts = [x.strip() for x in row]
        lon = float(parts[1])
        lat = float(parts[2])
        alt = float(parts[3])
        gps_coords.append((lon, lat, alt))

print("GPS coordinates (Lon, Lat, Alt):")
for i, (lon, lat, alt) in enumerate(gps_coords):
    print(f"  {i}: {lon:.8f}, {lat:.8f}, {alt:.2f}")

# Convert GPS to UTM Zone 36S
# Create transformer from WGS84 (lat/lon) to UTM Zone 36S
transformer = Transformer.from_crs("EPSG:4326", "EPSG:32736", always_xy=True)

gps_utm = []
for lon, lat, alt in gps_coords:
    easting, northing = transformer.transform(lon, lat)
    gps_utm.append((easting, northing, alt))

print("\nGPS coordinates converted to UTM 36S (Easting, Northing, Alt):")
for i, (e, n, a) in enumerate(gps_utm):
    print(f"  {i}: {e:.2f}, {n:.2f}, {a:.2f}")

# Read sango_survey_gt.json
json_file = 'viewer-vite/viewer/public/sango_survey_gt.json'
with open(json_file, 'r') as f:
    data = json.load(f)

# Get scene center
scene_center = data['coordinate_system']['scene_center']
print(f"\nScene center: {scene_center}")

# Get first 5 camera positions from poses_forward_up
camera_positions = []
for i in range(5):
    relative_pos = data['poses_forward_up'][i]['position']
    # Convert to absolute coordinates by adding scene_center
    absolute_pos = [
        relative_pos[0] + scene_center[0],
        relative_pos[1] + scene_center[1],
        relative_pos[2] + scene_center[2]
    ]
    camera_positions.append(absolute_pos)

print("\nCamera positions from sango_survey_gt.json (UTM 36S):")
for i, pos in enumerate(camera_positions):
    print(f"  {i}: {pos[0]:.2f}, {pos[1]:.2f}, {pos[2]:.2f}")

# Extract eastings, northings, and altitudes for plotting
indices = list(range(5))

gps_eastings = [coord[0] for coord in gps_utm]
gps_northings = [coord[1] for coord in gps_utm]
gps_altitudes = [coord[2] for coord in gps_utm]

cam_eastings = [pos[0] for pos in camera_positions]
cam_northings = [pos[1] for pos in camera_positions]
cam_altitudes = [pos[2] for pos in camera_positions]

# Calculate differences
print("\nDifferences (GPS - Camera):")
for i in range(5):
    de = gps_eastings[i] - cam_eastings[i]
    dn = gps_northings[i] - cam_northings[i]
    da = gps_altitudes[i] - cam_altitudes[i]
    print(f"  {i}: dE={de:+.2f}m, dN={dn:+.2f}m, dAlt={da:+.2f}m")

# Create plots
fig, axes = plt.subplots(1, 3, figsize=(15, 5))

# Calculate the range needed for Easting and Northing to use the same scale
all_eastings = gps_eastings + cam_eastings
all_northings = gps_northings + cam_northings

easting_range = max(all_eastings) - min(all_eastings)
northing_range = max(all_northings) - min(all_northings)

# Use the larger range for both plots
common_range = max(easting_range, northing_range)

# Add some padding (10% on each side)
padding = common_range * 0.1
common_range_padded = common_range + 2 * padding

# Calculate y-limits for each plot centered on the data
easting_center = (max(all_eastings) + min(all_eastings)) / 2
northing_center = (max(all_northings) + min(all_northings)) / 2

easting_ylim = [easting_center - common_range_padded / 2, easting_center + common_range_padded / 2]
northing_ylim = [northing_center - common_range_padded / 2, northing_center + common_range_padded / 2]

# Plot 1: Index vs Easting
axes[0].plot(indices, gps_eastings, 'o-', color='blue', label='GPS (6DOF.csv)', markersize=8)
axes[0].plot(indices, cam_eastings, 's-', color='red', label='Camera (sango_survey_gt.json)', markersize=8)
axes[0].set_xlabel('Image Index')
axes[0].set_ylabel('Easting (m)')
axes[0].set_title('Easting Comparison')
axes[0].set_ylim(easting_ylim)
axes[0].legend()
axes[0].grid(True, alpha=0.3)

# Plot 2: Index vs Northing
axes[1].plot(indices, gps_northings, 'o-', color='blue', label='GPS (6DOF.csv)', markersize=8)
axes[1].plot(indices, cam_northings, 's-', color='red', label='Camera (sango_survey_gt.json)', markersize=8)
axes[1].set_xlabel('Image Index')
axes[1].set_ylabel('Northing (m)')
axes[1].set_title('Northing Comparison')
axes[1].set_ylim(northing_ylim)
axes[1].legend()
axes[1].grid(True, alpha=0.3)

# Plot 3: Index vs Altitude
axes[2].plot(indices, gps_altitudes, 'o-', color='blue', label='GPS (6DOF.csv)', markersize=8)
axes[2].plot(indices, cam_altitudes, 's-', color='red', label='Camera (sango_survey_gt.json)', markersize=8)
axes[2].set_xlabel('Image Index')
axes[2].set_ylabel('Altitude AMSL (m)')
axes[2].set_title('Altitude Comparison')
axes[2].legend()
axes[2].grid(True, alpha=0.3)

plt.tight_layout()
plt.savefig('coordinate_comparison.png', dpi=150, bbox_inches='tight')
print("\nPlot saved as 'coordinate_comparison.png'")
plt.show()

