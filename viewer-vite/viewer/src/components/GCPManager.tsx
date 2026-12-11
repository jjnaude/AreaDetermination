import React from 'react';
import type { GCP } from './gcpTypes';

interface GCPManagerProps {
  gcps: GCP[];
  onDeleteGCP: (id: string) => void;
  onClearAll: () => void;
  onExportGCPs: () => void;
  totalPairedGCPs: number;
}

const GCPManager: React.FC<GCPManagerProps> = ({ gcps, onDeleteGCP, onClearAll, onExportGCPs, totalPairedGCPs }) => {
  const pairedGCPs = gcps.filter(g => g.isPaired);
  const unpairedGCPs = gcps.filter(g => !g.isPaired);

  return (
    <div>
      <h3 style={{ margin: '0 0 0.75rem 0', fontSize: '1rem', fontWeight: 600 }}>
        Ground Control Points
      </h3>
      
      <div style={{ marginBottom: '0.75rem', fontSize: '0.85rem' }}>
        <div><strong>This image:</strong></div>
        <div style={{ marginLeft: '1rem' }}>Paired: {pairedGCPs.length}</div>
        <div style={{ marginLeft: '1rem' }}>Unpaired: {unpairedGCPs.length}</div>
        <div style={{ marginTop: '0.5rem' }}><strong>Total (all images):</strong> {totalPairedGCPs} paired</div>
      </div>

      {gcps.length > 0 && (
        <div style={{ marginBottom: '0.75rem' }}>
          {gcps.map((gcp, index) => {
            // Calculate reprojection error if available
            let reprojectionError: number | null = null;
            if (gcp.projected_pixel && gcp.imagePoint) {
              const dx = gcp.projected_pixel.x - gcp.imagePoint.x;
              const dy = gcp.projected_pixel.y - gcp.imagePoint.y;
              reprojectionError = Math.sqrt(dx * dx + dy * dy);
            }
            
            // Calculate 3D position error if available
            let positionError3D: number | null = null;
            if (gcp.backprojected_point && gcp.terrainPoint) {
              const dLat = (gcp.backprojected_point.latitude - gcp.terrainPoint.latitude) * 111320;
              const dLon = (gcp.backprojected_point.longitude - gcp.terrainPoint.longitude) * 111320 * Math.cos(gcp.terrainPoint.latitude * Math.PI / 180);
              const dHeight = gcp.backprojected_point.height - gcp.terrainPoint.height;
              positionError3D = Math.sqrt(dLat * dLat + dLon * dLon + dHeight * dHeight);
            }
            
            return (
              <div
                key={gcp.id}
                style={{
                  padding: '0.5rem',
                  marginBottom: '0.5rem',
                  backgroundColor: gcp.isPaired ? '#e8f5e9' : '#fff3e0',
                  borderRadius: '4px',
                  borderLeft: `4px solid ${getGCPColor(index)}`,
                  fontSize: '0.8rem',
                }}
              >
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.25rem' }}>
                  <strong>GCP #{index + 1}</strong>
                  <button
                    onClick={() => onDeleteGCP(gcp.id)}
                    style={{
                      padding: '0.25rem 0.5rem',
                      fontSize: '0.75rem',
                      backgroundColor: '#f44336',
                      color: 'white',
                      border: 'none',
                      borderRadius: '3px',
                      cursor: 'pointer',
                    }}
                  >
                    Delete
                  </button>
                </div>
                <div style={{ fontSize: '0.75rem', color: '#666' }}>
                  {gcp.imagePoint && <div>Image: ({gcp.imagePoint.x.toFixed(0)}, {gcp.imagePoint.y.toFixed(0)})</div>}
                  {gcp.terrainPoint && (
                    <div>Terrain: {gcp.terrainPoint.latitude.toFixed(6)}°, {gcp.terrainPoint.longitude.toFixed(6)}°</div>
                  )}
                </div>
                
                {/* Show accuracy metrics if available */}
                {(reprojectionError !== null || positionError3D !== null) && (
                  <div style={{ 
                    marginTop: '0.5rem', 
                    paddingTop: '0.5rem', 
                    borderTop: '1px solid rgba(0,0,0,0.1)',
                    fontSize: '0.75rem',
                    color: '#333'
                  }}>
                    <div style={{ fontWeight: 600, marginBottom: '0.25rem' }}>Accuracy:</div>
                    {reprojectionError !== null && (
                      <div style={{ 
                        color: reprojectionError < 5 ? '#4caf50' : reprojectionError < 10 ? '#ff9800' : '#f44336'
                      }}>
                        Reprojection: {reprojectionError.toFixed(2)} px
                      </div>
                    )}
                    {positionError3D !== null && (
                      <div style={{ 
                        color: positionError3D < 1 ? '#4caf50' : positionError3D < 5 ? '#ff9800' : '#f44336'
                      }}>
                        3D Position: {positionError3D.toFixed(2)} m
                      </div>
                    )}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}

      <div style={{ display: 'flex', gap: '0.5rem', flexDirection: 'column' }}>
        <button
          onClick={onExportGCPs}
          disabled={totalPairedGCPs === 0}
          style={{
            padding: '0.5rem',
            backgroundColor: totalPairedGCPs > 0 ? '#4caf50' : '#ccc',
            color: 'white',
            border: 'none',
            borderRadius: '4px',
            cursor: totalPairedGCPs > 0 ? 'pointer' : 'not-allowed',
            fontSize: '0.85rem',
            fontWeight: 500,
          }}
        >
          Export All GCPs ({totalPairedGCPs})
        </button>
        <button
          onClick={onClearAll}
          disabled={gcps.length === 0}
          style={{
            padding: '0.5rem',
            backgroundColor: gcps.length > 0 ? '#ff9800' : '#ccc',
            color: 'white',
            border: 'none',
            borderRadius: '4px',
            cursor: gcps.length > 0 ? 'pointer' : 'not-allowed',
            fontSize: '0.85rem',
          }}
        >
          Clear All
        </button>
      </div>

      <div style={{ marginTop: '0.75rem', fontSize: '0.75rem', color: '#666', lineHeight: 1.4 }}>
        <div><strong>Instructions:</strong></div>
        <div>• Click image, then Cesium to create pair</div>
        <div>• Drag markers to adjust position</div>
        <div>• Colors/numbers show pairing</div>
      </div>
    </div>
  );
};

// Helper function to get consistent colors for GCP pairs
export function getGCPColor(index: number): string {
  const colors = [
    '#f44336', '#e91e63', '#9c27b0', '#673ab7', '#3f51b5',
    '#2196f3', '#03a9f4', '#00bcd4', '#009688', '#4caf50',
    '#8bc34a', '#cddc39', '#ffeb3b', '#ffc107', '#ff9800',
  ];
  return colors[index % colors.length];
}

export default GCPManager;

