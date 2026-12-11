import { useEffect, useRef, useState } from 'react'
import ViewerApp from './components/ViewerApp'
import type { GCP, ImagePoint, TerrainPoint } from './components/gcpTypes'
import proj4 from 'proj4'


import * as Cesium from "cesium";

if (typeof window !== "undefined") {
  // Optional: make it globally accessible in console
  (window as any).Cesium = Cesium;
}

interface CameraData {
  filename: string;
  longitude: number;
  latitude: number;
  height: number;
  forward_enu: [number, number, number]; // Forward vector in ENU (East-North-Up) space
  up_enu: [number, number, number];      // Up vector in ENU space
}

interface ProblemData {
  format_version: string;
  metadata: any;
  poses?: number[][]; // Legacy field
  poses_axis_angle?: number[][];
  poses_forward_up?: Array<{
    position: [number, number, number];
    orientation: {
      forward: [number, number, number];
      up: [number, number, number];
    };
  }>;
  ground_truth_poses?: number[][] | null;
  image_paths: string[];
  ground_correspondences: Array<{
    world_point: [number, number, number];
    image_index: number;
    pixel: [number, number];
    confidence?: number;
    projected_pixel?: [number, number];
    backprojected_point?: [number, number, number];
  }>;
  image_correspondences: any[];
  coordinate_system?: {
    type: string;
    utm_zone?: number;
    utm_hemisphere?: string;
    epsg_code?: number;
    scene_center?: [number, number, number];
    notes?: string;
  };
  overlapping_pairs?: number[][];
}

// GCPs organized by image filename
type GCPsByImage = Record<string, GCP[]>;

function App() {
  const [allCameraData, setAllCameraData] = useState<CameraData[]>([]);
  const [currentIndex, setCurrentIndex] = useState(0);
  const [gcpsByImage, setGCPsByImage] = useState<GCPsByImage>({});
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [problemData, setProblemData] = useState<ProblemData | null>(null);
  // Persist a file handle during session for direct saves (File System Access API)
  const fileHandleRef = useRef<any | null>(null);

  // Convert axis-angle to forward/up vectors in ENU space
  const axisAngleToForwardUp = (rx: number, ry: number, rz: number): { forward: [number, number, number], up: [number, number, number] } => {
    const angle = Math.sqrt(rx * rx + ry * ry + rz * rz);
    if (angle < 1e-10) {
      // No rotation - default to looking down (forward = [0, 0, -1]) and north as up
      return { 
        forward: [0, 0, -1] as [number, number, number], 
        up: [0, 1, 0] as [number, number, number] 
      };
    }
    
    const ax = rx / angle;
    const ay = ry / angle;
    const az = rz / angle;
    
    const c = Math.cos(angle);
    const s = Math.sin(angle);
    const t = 1 - c;
    
    // Build rotation matrix from axis-angle (Rodrigues' formula)
    // We only need columns 1 (up) and 2 (forward) of the rotation matrix
    const R12 = t * ax * ay - s * az;
    const R13 = t * ax * az + s * ay;
    const R22 = t * ay * ay + c;
    const R23 = t * ay * az - s * ax;
    const R32 = t * ay * az + s * ax;
    const R33 = t * az * az + c;
    
    // Extract forward (column 2) and up (column 1) from rotation matrix
    // Assuming the rotation matrix transforms from camera frame to world (ENU) frame
    const forward: [number, number, number] = [R13, R23, R33];
    const up: [number, number, number] = [R12, R22, R32];
    
    return { forward, up };
  };

  // Load camera data from unified JSON format
  useEffect(() => {
    const loadCameraData = async () => {
      try {
        const response = await fetch(`./last_transect_problem2.json?t=${Date.now()}`);
        if (!response.ok) {
          throw new Error('Failed to load problem data');
        }
        
        const data: ProblemData = await response.json();
        setProblemData(data);
        
        // Determine which pose format to use (prefer poses_forward_up)
        let numPoses = 0;
        let useForwardUp = false;
        
        if (data.poses_forward_up && data.poses_forward_up.length > 0) {
          numPoses = data.poses_forward_up.length;
          useForwardUp = true;
          console.log('Using poses_forward_up format');
        } else if (data.poses_axis_angle && data.poses_axis_angle.length > 0) {
          numPoses = data.poses_axis_angle.length;
          console.log('Using poses_axis_angle format');
        } else if (data.poses && data.poses.length > 0) {
          numPoses = data.poses.length;
          console.log('Using legacy poses format');
        } else {
          throw new Error('No camera poses in problem data');
        }
        
        // Setup coordinate transformation
        const coordSys = data.coordinate_system;
        let utmToLatLon: ((x: number, y: number) => [number, number]) | null = null;
        
        if (coordSys && coordSys.type === 'UTM') {
          const utmZone = coordSys.utm_zone;
          const hemisphere = coordSys.utm_hemisphere;
          const utmProj = `+proj=utm +zone=${utmZone} ${hemisphere === 'S' ? '+south' : ''} +datum=WGS84`;
          const wgs84Proj = '+proj=longlat +datum=WGS84';
          
          utmToLatLon = (x: number, y: number) => {
            const [lon, lat] = proj4(utmProj, wgs84Proj, [x, y]);
            return [lon, lat];
          };
        }
        
        // Convert poses to camera data
        const allData: CameraData[] = [];
        const sceneCenter = coordSys?.scene_center || [0, 0, 0];
        
        for (let i = 0; i < numPoses; i++) {
          let relX: number, relY: number, relZ: number;
          let forward_enu: [number, number, number];
          let up_enu: [number, number, number];
          
          if (useForwardUp && data.poses_forward_up) {
            // Use forward/up format directly (already in ENU space)
            const pose = data.poses_forward_up[i];
            [relX, relY, relZ] = pose.position;
            forward_enu = pose.orientation.forward;
            // Flip the up vector, because in the optimisation environment up refers to direction of increasing y coordinate.
            
            up_enu =  [-pose.orientation.up[0], -pose.orientation.up[1], -pose.orientation.up[2]];
          } else {
            // Use axis-angle format - convert to forward/up in ENU space
            const poses = data.poses_axis_angle || data.poses;
            if (!poses) throw new Error('No pose data available');
            
            const pose = poses[i];
            [relX, relY, relZ] = pose.slice(0, 3);
            const [rx, ry, rz] = pose.slice(3, 6);
            
            // Convert axis-angle to forward/up vectors
            const vectors = axisAngleToForwardUp(rx, ry, rz);
            forward_enu = vectors.forward;
            up_enu = vectors.up;
            
            // Debug log for axis-angle conversion
            console.log(`[Axis-Angle] Pose ${i}  file:${data.image_paths[i] || `image_${i}.jpg`}`);
            console.log(`  axis-angle: [${rx.toFixed(6)}, ${ry.toFixed(6)}, ${rz.toFixed(6)}]`);
            console.log(`  forward_enu: [${forward_enu[0].toFixed(6)}, ${forward_enu[1].toFixed(6)}, ${forward_enu[2].toFixed(6)}]`);
            console.log(`  up_enu: [${up_enu[0].toFixed(6)}, ${up_enu[1].toFixed(6)}, ${up_enu[2].toFixed(6)}]`);
          }
          
          // Convert to absolute coordinates
          const absX = sceneCenter[0] + relX;
          const absY = sceneCenter[1] + relY;
          const absZ = sceneCenter[2] + relZ;
          
          // Convert UTM to lat/lon
          let lon, lat;
          if (utmToLatLon) {
            [lon, lat] = utmToLatLon(absX, absY);
          } else {
            lon = absX;
            lat = absY;
          }

          // If input forward/up were defined in UTM grid axes, rotate them
          // to true-ENU by meridian convergence (grid→true).
          if (coordSys && coordSys.type === 'UTM') {
            const zone = coordSys.utm_zone!;
            const lon0 = (zone * 6 - 183); // central meridian (deg)
            const dLon = lon - lon0;
            const dLonRad = Cesium.Math.toRadians(dLon);
            const latRad = Cesium.Math.toRadians(lat);
            const gamma = Math.atan(Math.tan(dLonRad) * Math.sin(latRad)); // radians

            // Debug logs
            const gammaDeg = Cesium.Math.toDegrees(gamma);
            const fBefore: [number, number, number] = [...forward_enu] as [number, number, number];
            const uBefore: [number, number, number] = [...up_enu] as [number, number, number];
            // eslint-disable-next-line no-console
            console.groupCollapsed(`[UTM→ENU] Pose ${i}  file:${data.image_paths[i] || `image_${i}.jpg`}`);
            // eslint-disable-next-line no-console
            console.log(`  lon=${lon.toFixed(7)}° lat=${lat.toFixed(7)}° zone=${zone}  lon0=${lon0.toFixed(3)}°  dLon=${dLon.toFixed(3)}°  gamma=${gammaDeg.toFixed(4)}°`);
            // eslint-disable-next-line no-console
            console.log('  forward(before)=', fBefore, '  up(before)=', uBefore);

            const cosg = Math.cos(gamma), sing = Math.sin(gamma);
            const rotXY = (v: [number, number, number]): [number, number, number] => {
              const x = v[0], y = v[1];
              return [cosg * x - sing * y, sing * x + cosg * y, v[2]];
            };
            forward_enu = rotXY(forward_enu);
            up_enu = rotXY(up_enu);

            // eslint-disable-next-line no-console
            console.log('  forward(after)=', forward_enu, '  up(after)=', up_enu);
            // eslint-disable-next-line no-console
            console.groupEnd();
          }
          
          const filename = data.image_paths[i] || `image_${i}.jpg`;
            
          // Final debug log
          console.log(`[Final] Pose ${i}  file:${filename}`);
          console.log(`  position: [${lon.toFixed(7)}, ${lat.toFixed(7)}, ${absZ.toFixed(3)}]`);
          console.log(`  forward_enu: [${forward_enu[0].toFixed(6)}, ${forward_enu[1].toFixed(6)}, ${forward_enu[2].toFixed(6)}]`);
          console.log(`  up_enu: [${up_enu[0].toFixed(6)}, ${up_enu[1].toFixed(6)}, ${up_enu[2].toFixed(6)}]`);
          console.log('---');
            
          allData.push({
            filename,
            longitude: lon,
            latitude: lat,
            height: absZ,
            forward_enu,
            up_enu
          });
        }
        
        setAllCameraData(allData);
        
        // Load existing GCPs from the problem data
        const loadedGCPs: GCPsByImage = {};
        for (const gcp of data.ground_correspondences) {
          const imageFilename = data.image_paths[gcp.image_index];
          if (!loadedGCPs[imageFilename]) {
            loadedGCPs[imageFilename] = [];
          }
          
          // Convert world coordinates
          const [relWX, relWY, relWZ] = gcp.world_point;
          const absWX = sceneCenter[0] + relWX;
          const absWY = sceneCenter[1] + relWY;
          const absWZ = sceneCenter[2] + relWZ;
          
          let wLon, wLat;
          if (utmToLatLon) {
            [wLon, wLat] = utmToLatLon(absWX, absWY);
          } else {
            wLon = absWX;
            wLat = absWY;
          }
          
          // Load optional projected_pixel field
          let projected_pixel: ImagePoint | undefined;
          if (gcp.projected_pixel) {
            projected_pixel = { x: gcp.projected_pixel[0], y: gcp.projected_pixel[1] };
          }
          
          // Load optional backprojected_point field
          let backprojected_point: TerrainPoint | undefined;
          if (gcp.backprojected_point) {
            const [relBX, relBY, relBZ] = gcp.backprojected_point;
            const absBX = sceneCenter[0] + relBX;
            const absBY = sceneCenter[1] + relBY;
            const absBZ = sceneCenter[2] + relBZ;
            
            let bLon, bLat;
            if (utmToLatLon) {
              [bLon, bLat] = utmToLatLon(absBX, absBY);
            } else {
              bLon = absBX;
              bLat = absBY;
            }
            
            backprojected_point = { longitude: bLon, latitude: bLat, height: absBZ };
          }
          
          loadedGCPs[imageFilename].push({
            id: `gcp-${Date.now()}-${Math.random()}`,
            imagePoint: { x: gcp.pixel[0], y: gcp.pixel[1] },
            terrainPoint: { longitude: wLon, latitude: wLat, height: absWZ },
            isPaired: true,
            projected_pixel,
            backprojected_point
          });
        }
        
        setGCPsByImage(loadedGCPs);
        setLoading(false);
      } catch (err) {
        setError(err instanceof Error ? err.message : 'Unknown error');
        setLoading(false);
      }
    };
    
    loadCameraData();
  }, []);

  // Keyboard navigation
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      // Use Ctrl+Left/Right for navigation to avoid conflicts with camera controls
      if (e.ctrlKey && allCameraData.length > 0) {
        if (e.key === 'ArrowLeft') {
          e.preventDefault();
          setCurrentIndex(prev => (prev > 0 ? prev - 1 : allCameraData.length - 1));
        } else if (e.key === 'ArrowRight') {
          e.preventDefault();
          setCurrentIndex(prev => (prev < allCameraData.length - 1 ? prev + 1 : 0));
        }
      }
    };
    
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [allCameraData.length]);

  if (loading) {
    return (
      <div style={{
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        height: '100vh',
        fontFamily: "'Segoe UI', Tahoma, Geneva, Verdana, sans-serif",
        fontSize: '1.2rem'
      }}>
        Loading camera data...
      </div>
    );
  }

  if (error || allCameraData.length === 0) {
  return (
      <div style={{
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        height: '100vh',
        fontFamily: "'Segoe UI', Tahoma, Geneva, Verdana, sans-serif",
        fontSize: '1.2rem',
        color: '#e74c3c'
      }}>
        Error: {error || 'No camera data available'}
      </div>
    );
  }

  const cameraData = allCameraData[currentIndex];
  const imageUrl = `/images/${cameraData.filename}`;
  const cameraPose = {
    latitude: cameraData.latitude,
    longitude: cameraData.longitude,
    height: cameraData.height,
    forward_enu: cameraData.forward_enu,
    up_enu: cameraData.up_enu
  };

  // Get GCPs for current image
  const currentGCPs = gcpsByImage[cameraData.filename] || [];
  console.log('[App] Current image:', cameraData.filename, 'has', currentGCPs.length, 'GCPs:', currentGCPs.map(g => g.id));

  // Update GCPs for current image
  const handleGCPsChange = (newGCPs: GCP[]) => {
    console.log('[App.handleGCPsChange] Updating GCPs for image:', cameraData.filename);
    console.log('[App.handleGCPsChange] New GCPs count:', newGCPs.length);
    console.log('[App.handleGCPsChange] New GCPs IDs:', newGCPs.map(g => g.id));
    setGCPsByImage(prev => {
      console.log('[App.handleGCPsChange] Previous gcpsByImage:', Object.keys(prev).map(k => `${k}: ${prev[k].length} GCPs`));
      const updated = {
        ...prev,
        [cameraData.filename]: newGCPs
      };
      console.log('[App.handleGCPsChange] Updated gcpsByImage:', Object.keys(updated).map(k => `${k}: ${updated[k].length} GCPs`));
      return updated;
    });
  };

  const handlePrevious = () => {
    setCurrentIndex(prev => (prev > 0 ? prev - 1 : allCameraData.length - 1));
  };

  const handleNext = () => {
    setCurrentIndex(prev => (prev < allCameraData.length - 1 ? prev + 1 : 0));
  };

  const handleFirst = () => {
    setCurrentIndex(0);
  };

  const handleLast = () => {
    setCurrentIndex(allCameraData.length - 1);
  };

  const handleSkipForward10 = () => {
    setCurrentIndex(prev => Math.min(prev + 10, allCameraData.length - 1));
  };

  const handleSkipBackward10 = () => {
    setCurrentIndex(prev => Math.max(prev - 10, 0));
  };


  // Export all GCPs in unified format - SIMPLE APPROACH
  const handleExportAll = async () => {
    if (!problemData) {
      console.error('No problem data loaded');
      return;
    }
    
    // Setup coordinate transformation for export
    const coordSys = problemData.coordinate_system;
    const sceneCenter = coordSys?.scene_center || [0, 0, 0];
    
    let latLonToUTM: ((lon: number, lat: number) => [number, number]) | null = null;
    if (coordSys && coordSys.type === 'UTM') {
      const utmZone = coordSys.utm_zone;
      const hemisphere = coordSys.utm_hemisphere;
      const utmProj = `+proj=utm +zone=${utmZone} ${hemisphere === 'S' ? '+south' : ''} +datum=WGS84`;
      const wgs84Proj = '+proj=longlat +datum=WGS84';
      
      latLonToUTM = (lon: number, lat: number) => {
        const [x, y] = proj4(wgs84Proj, utmProj, [lon, lat]);
        return [x, y];
      };
    }
    
    // Convert ALL current GCPs to problem format (replace entire ground_correspondences)
    const ground_correspondences: Array<{
      world_point: [number, number, number];
      image_index: number;
      pixel: [number, number];
      confidence?: number;
    }> = [];
    
    for (const [filename, gcps] of Object.entries(gcpsByImage)) {
      const imageIndex = problemData.image_paths.indexOf(filename);
      if (imageIndex === -1) continue;
      
      for (const gcp of gcps.filter(g => g.isPaired && g.terrainPoint)) {
        // Convert lat/lon back to UTM
        let absX, absY;
        if (latLonToUTM && gcp.terrainPoint) {
          [absX, absY] = latLonToUTM(gcp.terrainPoint.longitude, gcp.terrainPoint.latitude);
        } else if (gcp.terrainPoint) {
          absX = gcp.terrainPoint.longitude;
          absY = gcp.terrainPoint.latitude;
        } else {
          continue;
        }
        
        // Convert to relative coordinates
        const relX = absX - sceneCenter[0];
        const relY = absY - sceneCenter[1];
        const relZ = gcp.terrainPoint!.height - sceneCenter[2];
        
        ground_correspondences.push({
          world_point: [relX, relY, relZ],
          image_index: imageIndex,
          pixel: [gcp.imagePoint!.x, gcp.imagePoint!.y],
          confidence: 1.0
        });
      }
    }

    // Create updated data by ONLY modifying ground_correspondences and metadata
    const updatedData = {
      ...problemData,
      ground_correspondences,
      metadata: {
        ...problemData.metadata,
        num_ground_correspondences: ground_correspondences.length,
        last_modified: new Date().toISOString()
      }
    };
    
    const json = JSON.stringify(updatedData, null, 2);
    console.log('Exported problem data with', ground_correspondences.length, 'GCPs (simple replace)');

    // Try to save directly to disk using the File System Access API
    try {
      const supportsFSA = typeof (window as any).showSaveFilePicker === 'function' || typeof (window as any).showDirectoryPicker === 'function';
      if (supportsFSA) {
        // If we already have a file handle from this session, reuse it
        if (!fileHandleRef.current) {
          // Ask user to pick the existing target file (recommended: select public/sango_survey.json)
          const handle = await (window as any).showSaveFilePicker({
            suggestedName: 'sango_survey.json',
            types: [{ description: 'JSON', accept: { 'application/json': ['.json'] } }]
          });
          fileHandleRef.current = handle;
        }

        const fileHandle = fileHandleRef.current;
        const writable = await fileHandle.createWritable();
        await writable.write(new Blob([json], { type: 'application/json' }));
        await writable.close();
        return; // Done
      }
    } catch (e) {
      console.warn('Direct save via File System Access API failed, falling back to download.', e);
    }

    // Fallback: download the file if direct save is not supported
    const blob = new Blob([json], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'sango_survey.json';
    a.click();
    URL.revokeObjectURL(url);
  };

  // Count total paired GCPs across all images
  const totalPairedGCPs = Object.values(gcpsByImage).reduce(
    (sum, gcps) => sum + gcps.filter(g => g.isPaired).length,
    0
  );

  return (
    <div style={{ display: 'flex', flexDirection: 'column', height: '100vh' }}>
        <ViewerApp
          imageUrl={imageUrl}
          imageName={cameraData.filename}
          cameraPose={cameraPose}
          hfov={26.8}  // Horizontal field of view in degrees - adjust to match your camera
          vfov={39.3}  // Vertical field of view in degrees - adjust to match your camera
          gcps={currentGCPs}
          imageCorrespondences={problemData?.image_correspondences || []}
          onGCPsChange={handleGCPsChange}
          onExportAll={handleExportAll}
          totalPairedGCPs={totalPairedGCPs}
          onPrevious={handlePrevious}
          onNext={handleNext}
          onFirst={handleFirst}
          onLast={handleLast}
          onSkipForward10={handleSkipForward10}
          onSkipBackward10={handleSkipBackward10}
          currentIndex={currentIndex}
          totalImages={allCameraData.length}
        />
    </div>
  )
}

export default App
