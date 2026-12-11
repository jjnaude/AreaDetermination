import React, { useState, useRef, useCallback, useEffect } from 'react';
import ImagePane from './ImagePane';
import CesiumPane from './CesiumPane';
import InfoPane from './InfoPane';
import { getGCPColor } from './GCPManager';
import type { GCP, ImagePoint, TerrainPoint, GCPMode } from './gcpTypes';

export interface CameraPose {
  latitude: number;
  longitude: number;
  height: number;
  forward_enu: [number, number, number]; // Forward vector in ENU (East-North-Up) space
  up_enu: [number, number, number];      // Up vector in ENU space
}

export interface ImageCorrespondence {
  image_index1: number;
  pixel1: [number, number];
  image_index2: number;
  pixel2: [number, number];
  confidence?: number;
  descriptor_distance?: number;
  is_inlier?: boolean;
  closest_epipolar_point1?: [number, number];
  closest_epipolar_point2?: [number, number];
  triangulated_point?: [number, number, number];
}

export interface ViewerAppProps {
  imageUrl: string;
  imageName?: string;
  cameraPose: CameraPose;
  hfov?: number; // Horizontal field of view in degrees
  vfov?: number; // Vertical field of view in degrees
  gcps: GCP[];
  imageCorrespondences?: ImageCorrespondence[];
  onGCPsChange: (gcps: GCP[]) => void;
  onExportAll: () => void;
  totalPairedGCPs: number;
  onPrevious?: () => void;
  onNext?: () => void;
  onFirst?: () => void;
  onLast?: () => void;
  onSkipForward10?: () => void;
  onSkipBackward10?: () => void;
  currentIndex?: number;
  totalImages?: number;
}

const ViewerApp: React.FC<ViewerAppProps> = ({ 
  imageUrl, 
  imageName, 
  cameraPose, 
  hfov = 27, 
  vfov = 39.6,
  gcps,
  imageCorrespondences = [],
  onGCPsChange,
  onExportAll,
  totalPairedGCPs,
  onPrevious,
  onNext,
  onFirst,
  onLast,
  onSkipForward10,
  onSkipBackward10,
  currentIndex,
  totalImages
}) => {
  const [mode, setMode] = useState<GCPMode>('none');
  const [pendingGCP, setPendingGCP] = useState<GCP | null>(null);
  const [imageDimensions, setImageDimensions] = useState<{ width: number; height: number } | undefined>();
  const [overlayOpacity, setOverlayOpacity] = useState<number>(0.5); // 0-1 range
  const [overlayEnabled, setOverlayEnabled] = useState<boolean>(false);
  
  // Use refs to avoid stale closures in event handlers
  const pendingGCPRef = useRef<GCP | null>(null);
  const gcpsRef = useRef<GCP[]>(gcps);
  const onGCPsChangeRef = useRef(onGCPsChange);
  const imageNameRef = useRef(imageName);
  
  pendingGCPRef.current = pendingGCP;
  gcpsRef.current = gcps;
  onGCPsChangeRef.current = onGCPsChange;
  imageNameRef.current = imageName;

  // Clear pending GCP when image changes
  useEffect(() => {
    setPendingGCP(null);
    setMode('none');
  }, [imageName]);

  // Keyboard shortcut to toggle overlay (O key)
  useEffect(() => {
    const handleKeyPress = (e: KeyboardEvent) => {
      if (e.key === 'o' || e.key === 'O') {
        setOverlayEnabled(prev => !prev);
      }
    };
    
    window.addEventListener('keydown', handleKeyPress);
    return () => window.removeEventListener('keydown', handleKeyPress);
  }, []);

  const handleImageClick = useCallback((point: ImagePoint) => {
    // Create a new GCP with image point, waiting for terrain point
    const newGCP: GCP = {
      id: `gcp-${Date.now()}`,
      imagePoint: point,
      terrainPoint: null,
      isPaired: false,
    };
    console.log('[handleImageClick] Creating pending GCP:', newGCP.id, 'for image:', imageNameRef.current);
    console.log('[handleImageClick] Current gcps count:', gcpsRef.current.length);
    setPendingGCP(newGCP);
    setMode('adding-terrain');
  }, []);

  const handleTerrainClick = useCallback((point: TerrainPoint) => {
    const pending = pendingGCPRef.current;
    const currentGCPs = gcpsRef.current;
    const currentImageName = imageNameRef.current;
    const currentOnGCPsChange = onGCPsChangeRef.current;
    
    console.log('[handleTerrainClick] Pending GCP:', pending?.id);
    console.log('[handleTerrainClick] Current image:', currentImageName);
    console.log('[handleTerrainClick] Current gcps count:', currentGCPs.length);
    console.log('[handleTerrainClick] Current gcps:', currentGCPs.map(g => g.id));
    if (pending) {
      // Complete the pair
      const completedGCP: GCP = {
        ...pending,
        terrainPoint: point,
        isPaired: true,
      };
      console.log('[handleTerrainClick] Creating completed GCP:', completedGCP.id);
      const newGCPs = [...currentGCPs, completedGCP];
      console.log('[handleTerrainClick] New gcps array:', newGCPs.map(g => g.id));
      currentOnGCPsChange(newGCPs);
      setPendingGCP(null);
      setMode('none');
    }
  }, []);

  const handleImageMarkerDrag = (id: string, newPoint: ImagePoint) => {
    const newGCPs = gcpsRef.current.map(gcp => 
      gcp.id === id ? { ...gcp, imagePoint: newPoint } : gcp
    );
    onGCPsChangeRef.current(newGCPs);
  };

  const handleTerrainMarkerDrag = (id: string, newPoint: TerrainPoint) => {
    const newGCPs = gcpsRef.current.map(gcp => 
      gcp.id === id ? { ...gcp, terrainPoint: newPoint } : gcp
    );
    onGCPsChangeRef.current(newGCPs);
  };

  const handleDeleteGCP = (id: string) => {
    const newGCPs = gcpsRef.current.filter(gcp => gcp.id !== id);
    onGCPsChangeRef.current(newGCPs);
    if (pendingGCPRef.current?.id === id) {
      setPendingGCP(null);
      setMode('none');
    }
  };

  const handleClearAll = () => {
    onGCPsChangeRef.current([]);
    setPendingGCP(null);
    setMode('none');
  };

  const allGCPs = pendingGCP ? [...gcps, pendingGCP] : gcps;

  return (
    <div style={{
      display: 'flex',
      flexDirection: 'column',
      height: '100vh',
      width: '100vw',
      fontFamily: "'Segoe UI', Tahoma, Geneva, Verdana, sans-serif",
      backgroundColor: '#f5f5f5',
      color: '#333',
    }}>
      {/* Header */}
      <div style={{
        backgroundColor: '#2c3e50',
        color: 'white',
        padding: '1rem',
        boxShadow: '0 2px 4px rgba(0,0,0,0.1)',
      }}>
        <h1 style={{ fontSize: '1.5rem', fontWeight: 600, margin: 0 }}>
          Aerial Image Viewer
        </h1>
      </div>

      {/* Main content area */}
      <div style={{
        display: 'flex',
        flex: 1,
        gap: '1rem',
        padding: '1rem',
        overflow: 'hidden',
        alignItems: 'flex-start', // Align items to top to handle aspect ratio constraints
        '--pane-height': 'calc(100vh - 120px)', // Reduced from 200px to account for header only
        '--active-height': 'calc(var(--pane-height) - 47px)',
        '--active-width': 'calc(var(--active-height) * 2 / 3)',
      } as React.CSSProperties}>
        {/* Left pane: Aerial Image */}
        <div style={{
          flex: '0 0 auto',
          height: 'var(--pane-height)',
          width: 'var(--active-width)',
          backgroundColor: 'white',
          borderRadius: '8px',
          boxShadow: '0 2px 8px rgba(0,0,0,0.1)',
          overflow: 'hidden',
          display: 'flex',
          flexDirection: 'column',
          minWidth: '400px', // Ensure minimum width for usability
        }}>
          <ImagePane 
            imageUrl={imageUrl} 
            imageName={imageName}
            gcps={allGCPs}
            imageCorrespondences={imageCorrespondences}
            currentImageIndex={currentIndex}
            onImageClick={handleImageClick}
            onMarkerDrag={handleImageMarkerDrag}
            getMarkerColor={(index) => getGCPColor(index)}
            onImageLoad={setImageDimensions}
          />
        </div>

        {/* Middle pane: Cesium View */}
        <div style={{
          flex: '0 0 auto',
          height: 'var(--pane-height)',
          width: 'var(--active-width)',
          backgroundColor: 'white',
          borderRadius: '8px',
          boxShadow: '0 2px 8px rgba(0,0,0,0.1)',
          overflow: 'hidden',
          display: 'flex',
          flexDirection: 'column',
          minWidth: '400px', // Ensure minimum width for usability
        }}>
        <CesiumPane
          cameraPose={cameraPose}
          hfov={hfov}
          vfov={vfov}
          gcps={allGCPs}
          onTerrainClick={handleTerrainClick}
          onMarkerDrag={handleTerrainMarkerDrag}
          getMarkerColor={(index) => getGCPColor(index)}
          mode={mode}
          imageUrl={imageUrl}
          overlayOpacity={overlayOpacity}
          overlayEnabled={overlayEnabled}
          onPrevious={onPrevious}
          onNext={onNext}
          onFirst={onFirst}
          onLast={onLast}
          onSkipForward10={onSkipForward10}
          onSkipBackward10={onSkipBackward10}
          currentIndex={currentIndex}
          totalImages={totalImages}
        />
        </div>

        {/* Right pane: Info Panel */}
        <div style={{
          flex: 1,
          height: 'var(--pane-height)',
          minWidth: '320px',
          display: 'flex',
          flexDirection: 'column',
        }}>
          <InfoPane
            imageName={imageName}
            imageDimensions={imageDimensions}
            cameraPose={cameraPose}
            hfov={hfov}
            vfov={vfov}
            gcps={gcps}
            onDeleteGCP={handleDeleteGCP}
            onClearAll={handleClearAll}
            onExportGCPs={onExportAll}
            totalPairedGCPs={totalPairedGCPs}
            overlayOpacity={overlayOpacity}
            onOverlayOpacityChange={setOverlayOpacity}
            overlayEnabled={overlayEnabled}
            onOverlayEnabledChange={setOverlayEnabled}
          />
        </div>
      </div>
    </div>
  );
};

export default ViewerApp;

