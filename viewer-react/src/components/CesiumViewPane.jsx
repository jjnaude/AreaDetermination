import React, { useEffect, useRef } from 'react';
import { Viewer } from 'resium';
import * as Cesium from 'cesium';

// Configure CesiumJS
Cesium.Ion.defaultAccessToken = import.meta.env.VITE_CESIUM_ION_TOKEN;

const CesiumViewPane = ({ imageData }) => {
  const cesiumRef = useRef();

  useEffect(() => {
    if (cesiumRef.current && imageData) {
      const viewer = cesiumRef.current.cesiumElement;
      
      // Position camera at GPS location with oblique view
      const cameraHeight = imageData.height - 544; // Adjust height offset as needed
      
      viewer.camera.setView({
        destination: Cesium.Cartesian3.fromDegrees(
          imageData.longitude,
          imageData.latitude,
          cameraHeight
        ),
        orientation: {
          heading: Cesium.Math.toRadians(180.0),
          pitch: Cesium.Math.toRadians(-20), // 20-degree angle to nadir
          roll: 0.0
        }
      });

      // Allow camera controls
      viewer.scene.screenSpaceCameraController.enableRotate = true;
      viewer.scene.screenSpaceCameraController.enableTilt = true;
      viewer.scene.screenSpaceCameraController.enableLook = true;
    }
  }, [imageData]);

  if (!imageData) {
    return (
      <div style={{ 
        height: '100%', 
        display: 'flex', 
        alignItems: 'center', 
        justifyContent: 'center',
        backgroundColor: '#1e1e1e',
        color: 'white'
      }}>
        <div style={{ textAlign: 'center' }}>
          <div style={{ marginBottom: '1rem' }}>No image data</div>
          <div style={{ fontSize: '0.9rem', color: '#ccc' }}>
            Select an image to view the synthetic terrain
          </div>
        </div>
      </div>
    );
  }

  return (
    <Viewer
      ref={cesiumRef}
      style={{ height: '100%', width: '100%' }}
      terrainProvider={Cesium.createWorldTerrainAsync()}
      baseLayerPicker={false}
      geocoder={false}
      homeButton={false}
      sceneModePicker={false}
      navigationHelpButton={false}
      animation={false}
      timeline={false}
      fullscreenButton={false}
      vrButton={false}
      infoBox={false}
      selectionIndicator={false}
    />
  );
};

export default CesiumViewPane;

