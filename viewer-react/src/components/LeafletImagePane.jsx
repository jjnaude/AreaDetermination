import React, { useEffect, useState } from 'react';
import { MapContainer, TileLayer, ImageOverlay, useMap } from 'react-leaflet';
import L from 'leaflet';

// Fix for default markers in react-leaflet
delete L.Icon.Default.prototype._getIconUrl;
L.Icon.Default.mergeOptions({
  iconRetinaUrl: 'https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/images/marker-icon-2x.png',
  iconUrl: 'https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/images/marker-icon.png',
  shadowUrl: 'https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/images/marker-shadow.png',
});

const LeafletImagePane = ({ imageData, onImageChange, allImages }) => {
  const [imageLoaded, setImageLoaded] = useState(false);
  const [imageBounds, setImageBounds] = useState(null);

  useEffect(() => {
    if (imageData) {
      setImageLoaded(false);
      // Calculate approximate image bounds based on GPS position
      // This is a rough approximation - you might want to refine this
      const lat = imageData.latitude;
      const lon = imageData.longitude;
      const offset = 0.001; // Adjust this based on your image coverage area
      
      const bounds = [
        [lat - offset, lon - offset],
        [lat + offset, lon + offset]
      ];
      setImageBounds(bounds);
      setImageLoaded(true);
    }
  }, [imageData]);

  if (!imageData || !imageLoaded) {
    return (
      <div style={{ 
        height: '100%', 
        display: 'flex', 
        alignItems: 'center', 
        justifyContent: 'center',
        backgroundColor: '#f8f9fa'
      }}>
        <div style={{ textAlign: 'center' }}>
          <div style={{ marginBottom: '1rem' }}>Loading image...</div>
          <div style={{ fontSize: '0.9rem', color: '#666' }}>
            {imageData?.filename || 'No image selected'}
          </div>
        </div>
      </div>
    );
  }

  return (
    <div style={{ height: '100%', position: 'relative' }}>
      <MapContainer
        center={[imageData.latitude, imageData.longitude]}
        zoom={18}
        style={{ height: '100%', width: '100%' }}
        zoomControl={true}
        scrollWheelZoom={true}
        doubleClickZoom={true}
        dragging={true}
      >
        <TileLayer
          url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
          attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
        />
        
        {imageBounds && (
          <ImageOverlay
            url={imageData.imagePath}
            bounds={imageBounds}
            opacity={0.8}
            alt={imageData.filename}
          />
        )}
        
        <MapController imageData={imageData} />
      </MapContainer>
      
      {/* Image info overlay */}
      <div style={{
        position: 'absolute',
        top: '10px',
        left: '10px',
        background: 'rgba(0, 0, 0, 0.8)',
        color: 'white',
        padding: '0.5rem',
        borderRadius: '4px',
        fontSize: '0.8rem',
        zIndex: 1000
      }}>
        <div><strong>{imageData.filename}</strong></div>
        <div>GPS: {imageData.longitude.toFixed(6)}, {imageData.latitude.toFixed(6)}</div>
        <div>Height: {imageData.height.toFixed(2)}m</div>
      </div>
      
      {/* Navigation controls */}
      <div style={{
        position: 'absolute',
        top: '10px',
        right: '10px',
        background: 'rgba(0, 0, 0, 0.8)',
        color: 'white',
        padding: '0.5rem',
        borderRadius: '4px',
        fontSize: '0.8rem',
        zIndex: 1000
      }}>
        <div style={{ marginBottom: '0.5rem' }}>
          <button 
            onClick={() => onImageChange(Math.max(0, allImages.findIndex(img => img.filename === imageData.filename) - 1))}
            disabled={allImages.findIndex(img => img.filename === imageData.filename) === 0}
            style={{ 
              marginRight: '0.5rem',
              padding: '0.25rem 0.5rem',
              fontSize: '0.8rem',
              backgroundColor: '#3498db',
              color: 'white',
              border: 'none',
              borderRadius: '3px',
              cursor: 'pointer'
            }}
          >
            ← Previous
          </button>
          <button 
            onClick={() => onImageChange(Math.min(allImages.length - 1, allImages.findIndex(img => img.filename === imageData.filename) + 1))}
            disabled={allImages.findIndex(img => img.filename === imageData.filename) === allImages.length - 1}
            style={{ 
              padding: '0.25rem 0.5rem',
              fontSize: '0.8rem',
              backgroundColor: '#3498db',
              color: 'white',
              border: 'none',
              borderRadius: '3px',
              cursor: 'pointer'
            }}
          >
            Next →
          </button>
        </div>
        <div>
          {allImages.findIndex(img => img.filename === imageData.filename) + 1} of {allImages.length}
        </div>
      </div>
    </div>
  );
};

// Component to handle map updates when image changes
const MapController = ({ imageData }) => {
  const map = useMap();
  
  useEffect(() => {
    if (imageData) {
      map.setView([imageData.latitude, imageData.longitude], 18);
    }
  }, [imageData, map]);
  
  return null;
};

export default LeafletImagePane;
