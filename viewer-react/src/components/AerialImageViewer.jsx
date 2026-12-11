import React, { useState, useEffect } from 'react';
import LeafletImagePane from './LeafletImagePane.jsx';
import CesiumViewPane from './CesiumViewPane.jsx';
import { loadImageData } from '../utils/gpsLoader.js';

const AerialImageViewer = () => {
  const [imageData, setImageData] = useState([]);
  const [currentImageIndex, setCurrentImageIndex] = useState(0);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const loadData = async () => {
      try {
        const data = await loadImageData();
        setImageData(data);
        setLoading(false);
      } catch (error) {
        console.error('Error loading image data:', error);
        setLoading(false);
      }
    };

    loadData();
  }, []);

  const handleImageChange = (index) => {
    setCurrentImageIndex(index);
  };

  if (loading) {
    return (
      <div className="main-content">
        <div className="pane">
          <h2>Loading...</h2>
          <div style={{ padding: '2rem', textAlign: 'center' }}>
            Loading GPS data and images...
          </div>
        </div>
        <div className="pane">
          <h2>Loading...</h2>
          <div style={{ padding: '2rem', textAlign: 'center' }}>
            Initializing CesiumJS...
          </div>
        </div>
      </div>
    );
  }

  if (imageData.length === 0) {
    return (
      <div className="main-content">
        <div className="pane">
          <h2>Error</h2>
          <div style={{ padding: '2rem', textAlign: 'center' }}>
            No image data found. Please check the GPS data file.
          </div>
        </div>
        <div className="pane">
          <h2>Error</h2>
          <div style={{ padding: '2rem', textAlign: 'center' }}>
            Cannot initialize without image data.
          </div>
        </div>
      </div>
    );
  }

  const currentImage = imageData[currentImageIndex];

  return (
    <>
      {/* Left Pane - Aerial Image with Leaflet */}
      <div className="pane">
        <h2>Aerial Image</h2>
        <div className="leaflet-pane">
          <LeafletImagePane 
            imageData={currentImage}
            onImageChange={handleImageChange}
            allImages={imageData}
          />
        </div>
      </div>

      {/* Right Pane - CesiumJS Synthetic View */}
      <div className="pane cesium-pane">
        <h2>CesiumJS Synthetic View</h2>
        <div className="cesium-container">
          <CesiumViewPane imageData={currentImage} />
        </div>
        <div className="cesium-info">
          <div>Camera Position: {currentImage?.longitude?.toFixed(6)}, {currentImage?.latitude?.toFixed(6)}</div>
          <div>Height: {currentImage?.height?.toFixed(2)}m</div>
          <div>Terrain: World Terrain (Cesium Ion)</div>
        </div>
      </div>
    </>
  );
};

export default AerialImageViewer;

