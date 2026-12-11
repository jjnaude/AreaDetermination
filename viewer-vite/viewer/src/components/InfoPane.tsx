import React from 'react';
import GCPManager from './GCPManager';
import type { GCP } from './gcpTypes';
import type { CameraPose } from './ViewerApp';

interface InfoPaneProps {
  imageName?: string;
  imageDimensions?: { width: number; height: number };
  cameraPose: CameraPose;
  hfov: number;
  vfov: number;
  gcps: GCP[];
  onDeleteGCP: (id: string) => void;
  onClearAll: () => void;
  onExportGCPs: () => void;
  totalPairedGCPs: number;
  overlayOpacity: number;
  onOverlayOpacityChange: (opacity: number) => void;
  overlayEnabled: boolean;
  onOverlayEnabledChange: (enabled: boolean) => void;
}

const InfoPane: React.FC<InfoPaneProps> = ({
  imageName,
  imageDimensions,
  cameraPose,
  hfov,
  vfov,
  gcps,
  onDeleteGCP,
  onClearAll,
  onExportGCPs,
  totalPairedGCPs,
  overlayOpacity,
  onOverlayOpacityChange,
  overlayEnabled,
  onOverlayEnabledChange,
}) => {
  // Calculate accuracy statistics
  const reprojectionErrors: number[] = [];
  const positionErrors3D: number[] = [];
  
  gcps.forEach(gcp => {
    if (gcp.projected_pixel && gcp.imagePoint) {
      const dx = gcp.projected_pixel.x - gcp.imagePoint.x;
      const dy = gcp.projected_pixel.y - gcp.imagePoint.y;
      reprojectionErrors.push(Math.sqrt(dx * dx + dy * dy));
    }
    
    if (gcp.backprojected_point && gcp.terrainPoint) {
      const dLat = (gcp.backprojected_point.latitude - gcp.terrainPoint.latitude) * 111320;
      const dLon = (gcp.backprojected_point.longitude - gcp.terrainPoint.longitude) * 111320 * Math.cos(gcp.terrainPoint.latitude * Math.PI / 180);
      const dHeight = gcp.backprojected_point.height - gcp.terrainPoint.height;
      positionErrors3D.push(Math.sqrt(dLat * dLat + dLon * dLon + dHeight * dHeight));
    }
  });
  
  const avgReprojectionError = reprojectionErrors.length > 0 
    ? reprojectionErrors.reduce((a, b) => a + b, 0) / reprojectionErrors.length 
    : null;
  const maxReprojectionError = reprojectionErrors.length > 0 
    ? Math.max(...reprojectionErrors) 
    : null;
  
  const avgPositionError = positionErrors3D.length > 0 
    ? positionErrors3D.reduce((a, b) => a + b, 0) / positionErrors3D.length 
    : null;
  const maxPositionError = positionErrors3D.length > 0 
    ? Math.max(...positionErrors3D) 
    : null;
  
  return (
    <div style={{
      flex: 1,
      display: 'flex',
      flexDirection: 'column',
      gap: '1rem',
      overflowY: 'auto',
      overflowX: 'hidden',
      padding: '1rem',
      backgroundColor: 'white',
      borderRadius: '8px',
      boxShadow: '0 2px 8px rgba(0,0,0,0.1)',
    }}>
      {/* GCP Manager */}
      <div style={{
        backgroundColor: '#f8f9fa',
        borderRadius: '6px',
        padding: '1rem',
      }}>
        <GCPManager
          gcps={gcps}
          onDeleteGCP={onDeleteGCP}
          onClearAll={onClearAll}
          onExportGCPs={onExportGCPs}
          totalPairedGCPs={totalPairedGCPs}
        />
      </div>

      {/* Accuracy Summary */}
      {(avgReprojectionError !== null || avgPositionError !== null) && (
        <div style={{
          backgroundColor: '#f8f9fa',
          borderRadius: '6px',
          padding: '1rem',
        }}>
          <h3 style={{ margin: '0 0 0.75rem 0', fontSize: '1rem', fontWeight: 600 }}>
            Accuracy Summary
          </h3>
          <div style={{ fontSize: '0.85rem', lineHeight: 1.6 }}>
            {avgReprojectionError !== null && (
              <div style={{ marginBottom: '0.5rem' }}>
                <div><strong>Reprojection Error:</strong></div>
                <div style={{ marginLeft: '1rem' }}>
                  <div style={{ color: avgReprojectionError < 5 ? '#4caf50' : avgReprojectionError < 10 ? '#ff9800' : '#f44336' }}>
                    Average: {avgReprojectionError.toFixed(2)} px
                  </div>
                  <div style={{ color: maxReprojectionError! < 5 ? '#4caf50' : maxReprojectionError! < 10 ? '#ff9800' : '#f44336' }}>
                    Maximum: {maxReprojectionError?.toFixed(2)} px
                  </div>
                </div>
              </div>
            )}
            {avgPositionError !== null && (
              <div>
                <div><strong>3D Position Error:</strong></div>
                <div style={{ marginLeft: '1rem' }}>
                  <div style={{ color: avgPositionError < 1 ? '#4caf50' : avgPositionError < 5 ? '#ff9800' : '#f44336' }}>
                    Average: {avgPositionError.toFixed(2)} m
                  </div>
                  <div style={{ color: maxPositionError! < 1 ? '#4caf50' : maxPositionError! < 5 ? '#ff9800' : '#f44336' }}>
                    Maximum: {maxPositionError?.toFixed(2)} m
                  </div>
                </div>
              </div>
            )}
            <div style={{ marginTop: '0.75rem', fontSize: '0.75rem', color: '#666', fontStyle: 'italic' }}>
              Hover over markers to see individual GCP accuracy
            </div>
          </div>
        </div>
      )}

      {/* Image Info */}
      <div style={{
        backgroundColor: '#f8f9fa',
        borderRadius: '6px',
        padding: '1rem',
      }}>
        <h3 style={{ margin: '0 0 0.75rem 0', fontSize: '1rem', fontWeight: 600 }}>
          Image Info
        </h3>
        <div style={{ fontSize: '0.85rem', lineHeight: 1.6 }}>
          {imageName && <div><strong>File:</strong> {imageName}</div>}
          {imageDimensions && (
            <div><strong>Dimensions:</strong> {imageDimensions.width} × {imageDimensions.height}</div>
          )}
        </div>
      </div>

      {/* Camera Info */}
      <div style={{
        backgroundColor: '#f8f9fa',
        borderRadius: '6px',
        padding: '1rem',
      }}>
        <h3 style={{ margin: '0 0 0.75rem 0', fontSize: '1rem', fontWeight: 600 }}>
          Camera Info
        </h3>
        <div style={{ fontSize: '0.85rem', lineHeight: 1.6, display: 'flex', flexDirection: 'column', gap: '0.5rem' }}>
          <div style={{ display: 'flex', gap: '1rem', flexWrap: 'wrap' }}>
            <div style={{ flex: '1', minWidth: '200px' }}>
              <div><strong>Position:</strong> {cameraPose.longitude.toFixed(6)}°, {cameraPose.latitude.toFixed(6)}°</div>
              <div><strong>Height:</strong> {cameraPose.height.toFixed(2)}m AMSL</div>
              <div><strong>FOV:</strong> H:{hfov.toFixed(1)}° V:{vfov.toFixed(1)}°</div>
            </div>
          </div>
          <div style={{ display: 'flex', gap: '1rem', flexWrap: 'wrap' }}>
            <div style={{ flex: '1', minWidth: '250px' }}>
              <div><strong>Forward (ENU):</strong></div>
              <div style={{ fontFamily: 'monospace', fontSize: '0.8rem', marginLeft: '0.5rem' }}>
                [{cameraPose.forward_enu[0].toFixed(3)}, {cameraPose.forward_enu[1].toFixed(3)}, {cameraPose.forward_enu[2].toFixed(3)}]
              </div>
            </div>
            <div style={{ flex: '1', minWidth: '250px' }}>
              <div><strong>Up (ENU):</strong></div>
              <div style={{ fontFamily: 'monospace', fontSize: '0.8rem', marginLeft: '0.5rem' }}>
                [{cameraPose.up_enu[0].toFixed(3)}, {cameraPose.up_enu[1].toFixed(3)}, {cameraPose.up_enu[2].toFixed(3)}]
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* Overlay Controls */}
      <div style={{
        backgroundColor: '#f8f9fa',
        borderRadius: '6px',
        padding: '1rem',
      }}>
        <h3 style={{ margin: '0 0 0.75rem 0', fontSize: '1rem', fontWeight: 600 }}>
          Image Overlay
        </h3>
        <div style={{ fontSize: '0.85rem', display: 'flex', flexDirection: 'column', gap: '0.75rem' }}>
          {/* Toggle */}
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
            <input
              type="checkbox"
              id="overlay-toggle"
              checked={overlayEnabled}
              onChange={(e) => onOverlayEnabledChange(e.target.checked)}
              style={{ cursor: 'pointer' }}
            />
            <label htmlFor="overlay-toggle" style={{ cursor: 'pointer', userSelect: 'none' }}>
              Enable Overlay (Press <strong>O</strong>)
            </label>
          </div>
          
          {/* Opacity Slider */}
          <div>
            <label htmlFor="overlay-opacity" style={{ display: 'block', marginBottom: '0.25rem' }}>
              <strong>Opacity:</strong> {(overlayOpacity * 100).toFixed(0)}%
            </label>
            <input
              type="range"
              id="overlay-opacity"
              min="0"
              max="100"
              value={overlayOpacity * 100}
              onChange={(e) => onOverlayOpacityChange(parseFloat(e.target.value) / 100)}
              disabled={!overlayEnabled}
              style={{
                width: '100%',
                cursor: overlayEnabled ? 'pointer' : 'not-allowed',
                opacity: overlayEnabled ? 1 : 0.5,
              }}
            />
          </div>
        </div>
      </div>

    </div>
  );
};

export default InfoPane;
