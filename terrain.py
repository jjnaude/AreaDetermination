import numpy as np
import rasterio
import elevation
import os
import utm
from dotenv import load_dotenv

load_dotenv()

START_LAT = float(os.getenv('START_LAT'))
START_LON = float(os.getenv('START_LON'))

# Get UTM zone from starting point
start_e, start_n, zone_number, zone_letter = utm.from_latlon(START_LAT, START_LON)


def generate_utm_grid(center_e, center_n, width_m, height_m, num_points):
    """
    Generate a grid of (easting, northing) points centered at (center_e, center_n).
    width_m, height_m: area size in meters
    spacing_m: grid spacing in meters
    Returns: (N, 2) array of (e, n)
    """    
    points=np.random.rand(num_points, 2)-0.5
    points[:,0] = center_e + points[:,0] * width_m
    points[:,1] = center_n + points[:,1] * height_m
    return points
    # half_w = width_m / 2
    # half_h = height_m / 2
    # es = np.arange(center_e - half_w, center_e + half_w, spacing_m)
    # ns = np.arange(center_n - half_h, center_n + half_h, spacing_m)
    # e_grid, n_grid = np.meshgrid(es, ns, indexing='ij')
    # points = np.stack([e_grid.ravel(), n_grid.ravel()], axis=1)
    # return points


def utm_to_latlon(utm_points, zone_number, zone_letter):
    """
    Convert (e, n) UTM points to (lat, lon).
    Returns: (N, 2) array of (lat, lon)
    """
    latlons = [utm.to_latlon(e, n, zone_number, zone_letter) for e, n in utm_points]
    return np.array(latlons)


def download_srtm(bounds_latlon, out_file='srtm_dem.tif'):
    """
    Download SRTM DEM for the given bounds (min_lon, min_lat, max_lon, max_lat).
    Expands bounds slightly to ensure coverage.
    """
    import time
    margin = 0.05  # degrees
    min_lon, min_lat, max_lon, max_lat = bounds_latlon
    min_lon -= margin
    min_lat -= margin
    max_lon += margin
    max_lat += margin
    if not os.path.exists(out_file):
        elevation.clip(bounds=(min_lon, min_lat, max_lon, max_lat), output=out_file, product='SRTM3')
        time.sleep(1)  # Wait for file system to catch up
    print(f"Checking for DEM file at: {os.path.abspath(out_file)}")
    if not os.path.exists(out_file):
        # Try the cache directory
        cache_path = os.path.expanduser('~/.cache/elevation/SRTM3/srtm_dem.tif')
        print(f"Checking for DEM file at: {cache_path}")
        if os.path.exists(cache_path):
            return cache_path
        raise FileNotFoundError(f"DEM file {out_file} was not created. Try increasing the bounding box or check SRTM data availability.")
    return out_file


def get_elevations(latlon_points, dem_file='srtm_dem.tif'):
    """
    Query rasterio DEM for elevations for each (lat, lon) point.
    Returns: (N,) array of elevations in meters.
    """
    elevations = []
    with rasterio.open(dem_file) as src:
        for lat, lon in latlon_points:
            try:
                row, col = src.index(lon, lat)
                elev = src.read(1)[row, col]
            except Exception:
                elev = 0  # or np.nan
            elevations.append(elev)
    return np.array(elevations, dtype=float)


if __name__ == "__main__":
    width_m, height_m, spacing_m = 2000, 2000, 50
    grid_utm = generate_utm_grid(start_e, start_n, width_m, height_m, spacing_m)
    grid_latlon = utm_to_latlon(grid_utm, zone_number, zone_letter)
    min_lat, max_lat = grid_latlon[:,0].min(), grid_latlon[:,0].max()
    min_lon, max_lon = grid_latlon[:,1].min(), grid_latlon[:,1].max()
    dem_file = download_srtm((min_lon, min_lat, max_lon, max_lat))
    elevations = get_elevations(grid_latlon, dem_file)
    utm_with_alt = np.hstack([grid_utm, elevations[:, None]])
    print("First 5 UTM points with alt:\n", utm_with_alt[:5]) 