import React, { useEffect, useState, useCallback } from 'react';
import { MapContainer, ImageOverlay, useMap, useMapEvents, Marker, Polyline, LayersControl, FeatureGroup, CircleMarker, Tooltip } from 'react-leaflet';
import { CRS, DivIcon } from 'leaflet';
import 'leaflet/dist/leaflet.css';
import type { GCP, ImagePoint } from './gcpTypes';
import type { ImageCorrespondence } from './ViewerApp';

const { Overlay } = LayersControl;

interface ImagePaneProps {
  imageUrl: string;
  imageName?: string;
  gcps: GCP[];
  imageCorrespondences?: ImageCorrespondence[];
  currentImageIndex?: number;
  onImageClick: (point: ImagePoint) => void;
  onMarkerDrag: (id: string, point: ImagePoint) => void;
  getMarkerColor: (index: number) => string;
  onImageLoad?: (dimensions: { width: number; height: number }) => void;
}

// Component to fit bounds after image loads with optimal zoom
function FitBounds({ bounds }: { bounds: [[number, number], [number, number]] }) {
  const map = useMap();
  
  const fitImageToContainer = useCallback(() => {
    if (map && map.getContainer()) {
      const container = map.getContainer();
      const containerWidth = container.clientWidth;
      const containerHeight = container.clientHeight;
      
      // Calculate the bounds dimensions
      const boundsWidth = bounds[1][1] - bounds[0][1]; // maxX - minX
      const boundsHeight = bounds[1][0] - bounds[0][0]; // maxY - minY
      
      // Calculate the scale factors for both dimensions
      const widthRatio = containerWidth / boundsWidth;
      const heightRatio = containerHeight / boundsHeight;
      
      // Use the smaller ratio to ensure the image fits completely
      const optimalScale = Math.min(widthRatio, heightRatio);
      
      // Calculate optimal zoom level using the standard formula
      const optimalZoom = Math.log2(optimalScale);
      
      // Center the map on the image
      const centerLat = bounds[0][0] + boundsHeight / 2;
      const centerLng = bounds[0][1] + boundsWidth / 2;
      
      // Set the view with the calculated zoom
      map.setView([centerLat, centerLng], optimalZoom);
      
      console.log('Snug fit calculation:', {
        containerWidth,
        containerHeight,
        boundsWidth,
        boundsHeight,
        widthRatio,
        heightRatio,
        optimalScale,
        optimalZoom
      });
    }
  }, [map, bounds]);
  
  useEffect(() => {
    // Wait for map to be ready, then fit the image
    const timer = setTimeout(fitImageToContainer, 100);
    
    // Also fit on window resize
    window.addEventListener('resize', fitImageToContainer);
    
    return () => {
      clearTimeout(timer);
      window.removeEventListener('resize', fitImageToContainer);
    };
  }, [fitImageToContainer]);
  
  return null;
}

// Component to handle map clicks for GCP creation
function ClickHandler({ 
  imageDimensions, 
  onImageClick 
}: { 
  imageDimensions: { width: number; height: number };
  onImageClick: (point: ImagePoint) => void;
}) {
  useMapEvents({
    click: (e) => {
      // Get coordinates in the simple CRS (y, x format from Leaflet)
      const { lat, lng } = e.latlng;
      
      // Convert to pixel coordinates (lat=y, lng=x in our simple CRS)
      const pixelX = lng;
      const pixelY = imageDimensions.height - lat; // Flip Y since image coords start at top
      
      onImageClick({ x: pixelX, y: pixelY });
    }
  });
  
  return null;
}

const ImagePane: React.FC<ImagePaneProps> = ({ imageUrl, gcps, imageCorrespondences = [], currentImageIndex, onImageClick, onMarkerDrag, getMarkerColor, onImageLoad }) => {
  const [imageDimensions, setImageDimensions] = useState<{ width: number; height: number } | null>(null);
  const [hoveredGCP, setHoveredGCP] = useState<GCP | null>(null);

  useEffect(() => {
    const img = new Image();
    img.onload = () => {
      const dims = { width: img.width, height: img.height };
      setImageDimensions(dims);
      if (onImageLoad) {
        onImageLoad(dims);
      }
    };
    img.onerror = () => {
      console.error('Failed to load image:', imageUrl);
    };
    img.src = imageUrl;
  }, [imageUrl, onImageLoad]);

  if (!imageDimensions) {
    return (
      <div style={{ display: 'flex', flexDirection: 'column', height: '100%' }}>
        <h2 style={{ 
          backgroundColor: '#34495e', 
          color: 'white', 
          padding: '0.75rem 1rem', 
          margin: 0, 
          fontSize: '1.1rem', 
          fontWeight: 500 
        }}>
          Aerial Image
        </h2>
        <div style={{ 
          flex: 1, 
          display: 'flex', 
          alignItems: 'center', 
          justifyContent: 'center',
          backgroundColor: '#f8f9fa'
        }}>
          Loading image...
        </div>
      </div>
    );
  }

  // Create bounds based on image dimensions
  const bounds: [[number, number], [number, number]] = [
    [0, 0],
    [imageDimensions.height, imageDimensions.width]
  ];

  return (
    <div style={{ display: 'flex', flexDirection: 'column', height: '100%' }}>
      <h2 style={{ 
        backgroundColor: '#34495e', 
        color: 'white', 
        padding: '0.75rem 1rem', 
        margin: 0, 
        fontSize: '1.1rem', 
        fontWeight: 500 
      }}>
        Aerial Image
      </h2>
      <div style={{ flex: 1, position: 'relative' }}>
        <MapContainer
          center={[imageDimensions.height / 2, imageDimensions.width / 2]}
          zoom={0}
          minZoom={-10}
          maxZoom={10}
          zoomSnap={0}
          crs={CRS.Simple}
          style={{ height: '100%', width: '100%', backgroundColor: '#2c2c2c' }}
          attributionControl={false}
          zoomControl={true}
          scrollWheelZoom={true}
        >
          <ImageOverlay url={imageUrl} bounds={bounds} />
          <FitBounds bounds={bounds} />
          <ClickHandler imageDimensions={imageDimensions} onImageClick={onImageClick} />
          
          {/* Render GCP markers */}
          {gcps.map((gcp, index) => {
            if (!gcp.imagePoint) return null;
            
            // Convert pixel coordinates back to Leaflet coordinates
            const lat = imageDimensions.height - gcp.imagePoint.y;
            const lng = gcp.imagePoint.x;
            const position: [number, number] = [lat, lng];
            
            return (
              <Marker
                key={gcp.id}
                position={position}
                icon={new DivIcon({
                  html: `<div style="
                    background: ${getMarkerColor(index)};
                    color: white;
                    width: 28px;
                    height: 28px;
                    border-radius: 50%;
                    display: flex;
                    align-items: center;
                    justify-content: center;
                    font-weight: bold;
                    font-size: 14px;
                    border: 3px solid white;
                    box-shadow: 0 2px 6px rgba(0,0,0,0.4);
                    opacity: ${gcp.isPaired ? 1 : 0.6};
                  ">${index + 1}</div>`,
                  className: '',
                  iconSize: [28, 28],
                  iconAnchor: [14, 14],
                })}
                draggable={true}
                eventHandlers={{
                  dragend: (e) => {
                    const marker = e.target;
                    const newLatLng = marker.getLatLng();
                    const newX = newLatLng.lng;
                    const newY = imageDimensions.height - newLatLng.lat;
                    onMarkerDrag(gcp.id, { x: newX, y: newY });
                  },
                  mouseover: () => setHoveredGCP(gcp),
                  mouseout: () => setHoveredGCP(null),
                }}
              />
            );
          })}
          
          {/* Render ghost marker for projected_pixel only */}
          {hoveredGCP && hoveredGCP.imagePoint && hoveredGCP.projected_pixel && (
            <Marker
              position={[
                imageDimensions.height - hoveredGCP.projected_pixel.y,
                hoveredGCP.projected_pixel.x
              ]}
              icon={new DivIcon({
                html: `<div style="
                  background: transparent;
                  color: #ff6b35;
                  width: 20px;
                  height: 20px;
                  border-radius: 50%;
                  display: flex;
                  align-items: center;
                  justify-content: center;
                  font-weight: bold;
                  font-size: 12px;
                  border: 2px dashed #ff6b35;
                  box-shadow: 0 2px 6px rgba(255,107,53,0.4);
                  opacity: 0.8;
                ">P</div>`,
                className: '',
                iconSize: [20, 20],
                iconAnchor: [10, 10],
              })}
            />
          )}
          
          {/* Render epipolar error lines with LayersControl */}
          {currentImageIndex !== undefined && (imageCorrespondences.length > 0) && (
            <LayersControl position="topright">
              {/* Epipolar errors where current image is image1 */}
              <Overlay checked name="Epipolar Errors (as Image 1)">
                <FeatureGroup>
                  {imageCorrespondences
                    .filter(corr => corr.image_index1 === currentImageIndex && corr.closest_epipolar_point1)
                    .map((corr, index) => {
                      const pixel1Lat = imageDimensions.height - corr.pixel1[1];
                      const pixel1Lng = corr.pixel1[0];
                      const epipolarLat = imageDimensions.height - corr.closest_epipolar_point1![1];
                      const epipolarLng = corr.closest_epipolar_point1![0];
                      
                      const isInlier = corr.is_inlier !== false; // Default to true if not specified
                      const lineColor = isInlier ? '#00ff00' : '#ff0000'; // Green for inliers, red for outliers
                      
                      return (
                        <React.Fragment key={`epipolar1-${index}`}>
                          {/* Line from pixel1 to closest epipolar point */}
                          <Polyline
                            positions={[
                              [pixel1Lat, pixel1Lng],
                              [epipolarLat, epipolarLng]
                            ]}
                            pathOptions={{
                              color: lineColor,
                              weight: 2,
                              opacity: 0.8
                            }}
                          />
                          {/* Solid circle at observed pixel (pixel1) */}
                          <CircleMarker
                            center={[pixel1Lat, pixel1Lng]}
                            radius={4}
                            pathOptions={{
                              fillColor: lineColor,
                              fillOpacity: 1,
                              color: '#ffffff',
                              weight: 1.5,
                              opacity: 1
                            }}
                          >
                            {corr.triangulated_point && (
                              <Tooltip sticky>
                                <div style={{ fontSize: '0.85em' }}>
                                  <strong>Image Correspondence</strong><br/>
                                  <strong>Images:</strong> {corr.image_index1} ↔ {corr.image_index2}<br/>
                                  <strong>Status:</strong> {isInlier ? 'Inlier' : 'Outlier'}<br/>
                                  <hr style={{ margin: '4px 0' }}/>
                                  <strong>Triangulated Point:</strong><br/>
                                  X: {corr.triangulated_point[0].toFixed(3)} m<br/>
                                  Y: {corr.triangulated_point[1].toFixed(3)} m<br/>
                                  Z: {corr.triangulated_point[2].toFixed(3)} m
                                  {corr.confidence !== undefined && (
                                    <>
                                      <hr style={{ margin: '4px 0' }}/>
                                      <strong>Confidence:</strong> {(corr.confidence * 100).toFixed(1)}%
                                    </>
                                  )}
                                </div>
                              </Tooltip>
                            )}
                          </CircleMarker>
                          {/* Hollow circle at closest epipolar point */}
                          <CircleMarker
                            center={[epipolarLat, epipolarLng]}
                            radius={4}
                            pathOptions={{
                              fillColor: 'transparent',
                              fillOpacity: 0,
                              color: lineColor,
                              weight: 2,
                              opacity: 1
                            }}
                          />
                        </React.Fragment>
                      );
                    })}
                </FeatureGroup>
              </Overlay>
              
              {/* Epipolar errors where current image is image2 */}
              <Overlay checked name="Epipolar Errors (as Image 2)">
                <FeatureGroup>
                  {imageCorrespondences
                    .filter(corr => corr.image_index2 === currentImageIndex && corr.closest_epipolar_point2)
                    .map((corr, index) => {
                      const pixel2Lat = imageDimensions.height - corr.pixel2[1];
                      const pixel2Lng = corr.pixel2[0];
                      const epipolarLat = imageDimensions.height - corr.closest_epipolar_point2![1];
                      const epipolarLng = corr.closest_epipolar_point2![0];
                      
                      const isInlier = corr.is_inlier !== false; // Default to true if not specified
                      const lineColor = isInlier ? '#00ff00' : '#ff0000'; // Green for inliers, red for outliers
                      
                      return (
                        <React.Fragment key={`epipolar2-${index}`}>
                          {/* Line from pixel2 to closest epipolar point */}
                          <Polyline
                            positions={[
                              [pixel2Lat, pixel2Lng],
                              [epipolarLat, epipolarLng]
                            ]}
                            pathOptions={{
                              color: lineColor,
                              weight: 2,
                              opacity: 0.8
                            }}
                          />
                          {/* Solid circle at observed pixel (pixel2) */}
                          <CircleMarker
                            center={[pixel2Lat, pixel2Lng]}
                            radius={4}
                            pathOptions={{
                              fillColor: lineColor,
                              fillOpacity: 1,
                              color: '#ffffff',
                              weight: 1.5,
                              opacity: 1
                            }}
                          >
                            {corr.triangulated_point && (
                              <Tooltip sticky>
                                <div style={{ fontSize: '0.85em' }}>
                                  <strong>Image Correspondence</strong><br/>
                                  <strong>Images:</strong> {corr.image_index1} ↔ {corr.image_index2}<br/>
                                  <strong>Status:</strong> {isInlier ? 'Inlier' : 'Outlier'}<br/>
                                  <hr style={{ margin: '4px 0' }}/>
                                  <strong>Triangulated Point:</strong><br/>
                                  X: {corr.triangulated_point[0].toFixed(3)} m<br/>
                                  Y: {corr.triangulated_point[1].toFixed(3)} m<br/>
                                  Z: {corr.triangulated_point[2].toFixed(3)} m
                                  {corr.confidence !== undefined && (
                                    <>
                                      <hr style={{ margin: '4px 0' }}/>
                                      <strong>Confidence:</strong> {(corr.confidence * 100).toFixed(1)}%
                                    </>
                                  )}
                                </div>
                              </Tooltip>
                            )}
                          </CircleMarker>
                          {/* Hollow circle at closest epipolar point */}
                          <CircleMarker
                            center={[epipolarLat, epipolarLng]}
                            radius={4}
                            pathOptions={{
                              fillColor: 'transparent',
                              fillOpacity: 0,
                              color: lineColor,
                              weight: 2,
                              opacity: 1
                            }}
                          />
                        </React.Fragment>
                      );
                    })}
                </FeatureGroup>
              </Overlay>
            </LayersControl>
          )}
        </MapContainer>
      </div>
      {/* Info panel hidden for now */}
      {/* {imageName && (
        <div style={{
          padding: '1rem',
          backgroundColor: 'white',
          borderTop: '1px solid #ddd',
          fontSize: '0.9rem'
        }}>
          <div><strong>Image:</strong> {imageName}</div>
          {imageDimensions && (
            <div><strong>Dimensions:</strong> {imageDimensions.width} × {imageDimensions.height}</div>
          )}
        </div>
      )} */}
    </div>
  );
};

export default ImagePane;

