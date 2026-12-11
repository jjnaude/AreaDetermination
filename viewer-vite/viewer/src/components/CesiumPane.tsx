import React, { useState, useEffect, useRef } from 'react';
import { Viewer, Camera, ScreenSpaceCameraController, Entity } from 'resium';
import { UrlTemplateImageryProvider, Ion, Cartesian3, Math as CesiumMath, Transforms, Matrix3, Matrix4, Cartographic, ScreenSpaceEventHandler, ScreenSpaceEventType, defined, createWorldTerrainAsync, sampleTerrainMostDetailed, PerspectiveFrustum, PostProcessStage } from 'cesium';
import 'cesium/Build/Cesium/Widgets/widgets.css';
import type { GCP, TerrainPoint } from './gcpTypes';

// Set the base URL for Cesium assets
(window as any).CESIUM_BASE_URL = '/cesium';

// Initialize Cesium Ion
Ion.defaultAccessToken = import.meta.env.VITE_CESIUM_ION_TOKEN;

// Helper function to create marker canvas (matching Leaflet style)
function createMarkerCanvas(label: string | number, color: string, isPaired: boolean, isGhost: boolean = false): HTMLCanvasElement {
  const canvas = document.createElement('canvas');
  const size = isGhost ? 20 : 28;
  canvas.width = size;
  canvas.height = size;
  const ctx = canvas.getContext('2d')!;
  
  if (isGhost) {
    // Draw solid background circle for ghost markers
    ctx.beginPath();
    ctx.arc(size / 2, size / 2, size / 2 - 1, 0, 2 * Math.PI);
    ctx.fillStyle = color;
    ctx.globalAlpha = 0.6;
    ctx.fill();
    
    // Draw dashed border
    ctx.setLineDash([4, 4]);
    ctx.beginPath();
    ctx.arc(size / 2, size / 2, size / 2 - 1, 0, 2 * Math.PI);
    ctx.strokeStyle = color;
    ctx.lineWidth = 3;
    ctx.globalAlpha = 1;
    ctx.stroke();
    ctx.setLineDash([]);
  } else {
    // Draw solid circle for regular markers
    ctx.beginPath();
    ctx.arc(size / 2, size / 2, size / 2 - 3, 0, 2 * Math.PI);
    ctx.fillStyle = color;
    ctx.globalAlpha = isPaired ? 1 : 0.6;
    ctx.fill();
    ctx.globalAlpha = 1;
    
    // Draw white border
    ctx.strokeStyle = 'white';
    ctx.lineWidth = 3;
    ctx.stroke();
  }
  
  // Draw label
  ctx.fillStyle = isGhost ? color : 'white';
  ctx.font = isGhost ? 'bold 12px sans-serif' : 'bold 14px sans-serif';
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';
  ctx.fillText(label.toString(), size / 2, size / 2);
  
  return canvas;
}

interface CameraPose {
  latitude: number;
  longitude: number;
  height: number;
  forward_enu: [number, number, number]; // Forward vector in ENU (East-North-Up) space
  up_enu: [number, number, number];      // Up vector in ENU space
}

interface CesiumPaneProps {
  cameraPose: CameraPose;
  hfov?: number; // Horizontal field of view in degrees
  vfov?: number; // Vertical field of view in degrees
  gcps: GCP[];
  onTerrainClick: (point: TerrainPoint) => void;
  onMarkerDrag: (id: string, point: TerrainPoint) => void;
  getMarkerColor: (index: number) => string;
  mode: string; // Mode for future use
  imageUrl: string; // Aerial image URL to overlay
  overlayOpacity: number; // 0-1 range
  overlayEnabled: boolean;
  onPrevious?: () => void;
  onNext?: () => void;
  onFirst?: () => void;
  onLast?: () => void;
  onSkipForward10?: () => void;
  onSkipBackward10?: () => void;
  currentIndex?: number;
  totalImages?: number;
}

const CesiumPane: React.FC<CesiumPaneProps> = ({ 
  cameraPose, 
  hfov = 60, 
  vfov = 45, 
  gcps, 
  onTerrainClick, 
  getMarkerColor, 
  imageUrl, 
  overlayOpacity, 
  overlayEnabled,
  onPrevious,
  onNext,
  onFirst,
  onLast,
  onSkipForward10,
  onSkipBackward10,
  currentIndex,
  totalImages
}) => {
  const [terrainProvider, setTerrainProvider] = useState<any>(undefined);
  const viewerRef = React.useRef<any>(null);
  const clickHandlerRef = React.useRef<ScreenSpaceEventHandler | null>(null);
  const overlayStageRef = useRef<PostProcessStage | null>(null);
  const [hoveredGCP, setHoveredGCP] = useState<{ gcp: GCP; index: number } | null>(null);

  //Load terrain provider and apply it to viewer when ready
  useEffect(() => {

    createWorldTerrainAsync()
      .then(provider => {
        console.log('Terrain provider loaded successfully');
        setTerrainProvider(provider);
        
        // Also apply it to the viewer if it's already created
        if (viewerRef.current?.cesiumElement) {
          viewerRef.current.cesiumElement.terrainProvider = provider;
          console.log('Terrain provider applied to existing viewer');
        }
      })
      .catch(error => {
        console.error('Failed to load terrain:', error);
        setTerrainProvider(null); // Use default ellipsoid
      });
  }, []);

  // Update imagery provider when selection changes
  // useEffect(() => {
  //   if (!viewerRef.current?.cesiumElement) return;
    
  //   const viewer = viewerRef.current.cesiumElement;
  //   const layers = viewer.imageryLayers;
    
  //   // Remove all existing imagery layers
  //   layers.removeAll();
    
  //   // Create and add the selected imagery provider
  //   const createImageryProvider = async () => {
  //     try {
  //       let imageryProvider;
        
  //       switch (selectedImagery) {
  //         case 'cesium-world':
  //           imageryProvider = await IonImageryProvider.fromAssetId(2);
  //           break;
  //         case 'google-satellite':
  //           imageryProvider = await IonImageryProvider.fromAssetId(3830182);
  //           break;
  //         case 'google-satellite-labels':
  //           imageryProvider = await IonImageryProvider.fromAssetId(3830183);
  //           break;
  //         case 'google-roadmap':
  //           imageryProvider = await IonImageryProvider.fromAssetId(3830184);
  //           break;
  //         case 'google-contour':
  //           imageryProvider = await IonImageryProvider.fromAssetId(3830186);
  //           break;
  //         case 'bing-aerial':
  //           imageryProvider = await BingMapsImageryProvider.fromUrl('https://dev.virtualearth.net', {
  //             mapStyle: BingMapsStyle.AERIAL,
  //           });
  //           break;
  //         case 'bing-aerial-labels':
  //           imageryProvider = await BingMapsImageryProvider.fromUrl('https://dev.virtualearth.net', {
  //             mapStyle: BingMapsStyle.AERIAL_WITH_LABELS_ON_DEMAND,
  //           });
  //           break;
  //         case 'bing-road':
  //           imageryProvider = await BingMapsImageryProvider.fromUrl('https://dev.virtualearth.net', {
  //             mapStyle: BingMapsStyle.ROAD_ON_DEMAND,
  //           });
  //           break;
  //         case 'sentinel-2':
  //           imageryProvider = await IonImageryProvider.fromAssetId(3954);
  //           break;
  //         case 'esri-world':
  //           imageryProvider = await IonImageryProvider.fromAssetId(4);
  //           break;
  //         case 'osm':
  //           imageryProvider = new OpenStreetMapImageryProvider({
  //             url: 'https://tile.openstreetmap.org/',
  //           });
  //           break;
  //         case 'natural-earth':
  //           imageryProvider = await IonImageryProvider.fromAssetId(3813);
  //           break;
  //         default:
  //           imageryProvider = await IonImageryProvider.fromAssetId(3830182);
  //       }
        
  //       // layers.addImageryProvider(imageryProvider);
  //       console.log('Imagery provider changed to:', selectedImagery);
  //     } catch (error) {
  //       console.error('Failed to load imagery provider:', error);
  //       // Fallback to default Cesium World Imagery
  //       const fallback = await IonImageryProvider.fromAssetId(2);
  //       //layers.addImageryProvider(fallback);
  //     }
  //   };
    
  //   createImageryProvider();
  // }, [selectedImagery]);
  
  // // Set camera FOV when viewer is ready and keep it enforced
  // useEffect(() => {
  //   if (viewerRef.current?.cesiumElement) {
  //     const viewer = viewerRef.current.cesiumElement;
  //     const canvas = viewer.canvas;
      
  //     // Apply terrain provider if it's already loaded
  //     if (terrainProvider) {
  //       viewer.terrainProvider = terrainProvider;
  //       console.log('Terrain provider applied on viewer mount');
  //     }
      
  //     // Calculate aspect ratio from FOVs
  //     const vfovRad = CesiumMath.toRadians(vfov);
  //     const hfovRad = CesiumMath.toRadians(hfov);
  //     const targetAspectRatio = Math.tan(hfovRad / 2) / Math.tan(vfovRad / 2);
      
  //     // Resize canvas to match the target aspect ratio
  //     const resizeCanvas = () => {
  //       const containerWidth = canvas.parentElement?.clientWidth || canvas.width;
  //       const containerHeight = canvas.parentElement?.clientHeight || canvas.height;
  //       const containerAspect = containerWidth / containerHeight;
        
  //       let canvasWidth, canvasHeight;
        
  //       if (containerAspect > targetAspectRatio) {
  //         // Container is wider than target, constrain by height
  //         canvasHeight = containerHeight;
  //         canvasWidth = containerHeight * targetAspectRatio;
  //       } else {
  //         // Container is taller than target, constrain by width
  //         canvasWidth = containerWidth;
  //         canvasHeight = containerWidth / targetAspectRatio;
  //       }
        
  //       canvas.width = canvasWidth;
  //       canvas.height = canvasHeight;
        
  //       // Also set the frustum
  //       if (viewer.camera.frustum) {
  //         viewer.camera.frustum.fov = vfovRad;
  //         viewer.camera.frustum.aspectRatio = targetAspectRatio;
  //       }
  //     };
      
  //     // Initial resize
  //     setTimeout(resizeCanvas, 100);
      
  //     // Resize on window resize
  //     window.addEventListener('resize', resizeCanvas);
      
  //     // Keep enforcing FOV on every render
  //     const removeListener = viewer.scene.preRender.addEventListener(() => {
  //       if (viewer.camera.frustum) {
  //         viewer.camera.frustum.fov = vfovRad;
  //         viewer.camera.frustum.aspectRatio = targetAspectRatio;
  //       }
  //     });
      
  //     return () => {
  //       window.removeEventListener('resize', resizeCanvas);
  //       removeListener();
  //     };
  //   }
  // }, [hfov, vfov, terrainProvider]);
  
  // Handle clicks for GCP creation - set up when viewer mounts
  useEffect(() => {
    // Add a delay to ensure viewer is fully initialized
    const timer = setTimeout(() => {
      if (viewerRef.current?.cesiumElement) {
        const viewer = viewerRef.current.cesiumElement;
        console.log('Cesium viewer ready, setting up click handler');
        
        // Enable depth testing against terrain for accurate picking
        viewer.scene.globe.depthTestAgainstTerrain = true;
        
        if (clickHandlerRef.current) {
          clickHandlerRef.current.destroy();
        }
        
        const handler = new ScreenSpaceEventHandler(viewer.scene.canvas);
        clickHandlerRef.current = handler;
        
        handler.setInputAction(async (movement: any) => {
          const scene = viewer.scene;
          
          // Pick the globe/ellipsoid to get lat/lon
          const ray = viewer.camera.getPickRay(movement.position);
          let cartesian = scene.globe.pick(ray, scene);
          
          if (defined(cartesian)) {
            // Get initial position (on ellipsoid)
            const cartographic = Cartographic.fromCartesian(cartesian);
            const longitude = CesiumMath.toDegrees(cartographic.longitude);
            const latitude = CesiumMath.toDegrees(cartographic.latitude);
            
            // Now query the actual terrain height at this location
            // Check if terrain provider is available on the scene
            const terrainProviderToUse = scene.terrainProvider;
            const hasRealTerrain = terrainProviderToUse && terrainProviderToUse.availability;
            
            if (hasRealTerrain) {
              try {
                const positions = [Cartographic.fromDegrees(longitude, latitude)];
                const updatedPositions = await sampleTerrainMostDetailed(terrainProviderToUse, positions);
                
                if (updatedPositions && updatedPositions[0] && updatedPositions[0].height !== undefined) {
                  const terrainHeight = updatedPositions[0].height;
                  
                  // Call the handler to create GCP
                  onTerrainClick({ longitude, latitude, height: terrainHeight });
                } else {
                  console.log('Terrain sampling returned no height');
                  console.log(`  Longitude: ${longitude.toFixed(8)}°`);
                  console.log(`  Latitude: ${latitude.toFixed(8)}°`);
                }
              } catch (error) {
                console.error('Error sampling terrain:', error);
                console.log(`  Longitude: ${longitude.toFixed(8)}°`);
                console.log(`  Latitude: ${latitude.toFixed(8)}°`);
                console.log(`  Height (ellipsoid): ${cartographic.height.toFixed(2)}m`);
              }
            } else {
              // No terrain provider, use ellipsoid height
              console.log('Cesium clicked (no terrain available):');
              console.log(`  Longitude: ${longitude.toFixed(8)}°`);
              console.log(`  Latitude: ${latitude.toFixed(8)}°`);
              console.log(`  Height (ellipsoid): ${cartographic.height.toFixed(2)}m`);
              console.log(`  Cartesian (ECEF): (${cartesian.x.toFixed(2)}, ${cartesian.y.toFixed(2)}, ${cartesian.z.toFixed(2)})`);
            }
          } else {
            console.log('Cesium clicked: No globe hit');
          }
        }, ScreenSpaceEventType.LEFT_CLICK);
        
        // Add mouse move handler for ghost markers
        handler.setInputAction((movement: any) => {
          const pickedObject = viewer.scene.pick(movement.endPosition);
          
          if (defined(pickedObject) && pickedObject.id && pickedObject.id.properties?.gcpIndex !== undefined) {
            const gcpIndex = pickedObject.id.properties.gcpIndex.getValue();
            const gcp = gcps[gcpIndex];
            if (gcp) {
              setHoveredGCP({
                gcp,
                index: gcpIndex
              });
            }
          } else {
            setHoveredGCP(null);
          }
        }, ScreenSpaceEventType.MOUSE_MOVE);
      }
    }, 500);
    
    return () => {
      clearTimeout(timer);
      if (clickHandlerRef.current) {
        clickHandlerRef.current.destroy();
        clickHandlerRef.current = null;
      }
    };
  }, [gcps]);

  // ... existing code ...

  // Hide the globe entirely
  // useEffect(() => {
  //   if (viewerRef.current?.cesiumElement) {
  //     const viewer = viewerRef.current.cesiumElement;
  //     viewer.scene.globe.show = false;
  //     // Optionally also disable sky atmosphere for cleaner look
  //     viewer.scene.skyAtmosphere.show = false;
  //     // And disable sun/moon rendering if desired
  //     viewer.scene.sun.show = false;
  //     viewer.scene.moon.show = false;
  //   }
  // }, [viewerRef.current]);

  // ... existing code ...
  
  // Camera position in ECEF
  const position = Cartesian3.fromDegrees(
    cameraPose.longitude,
    cameraPose.latitude,
    cameraPose.height
  );
  
  // Get the ENU to ECEF transformation matrix at the camera position
  const enuToEcefMatrix = Transforms.eastNorthUpToFixedFrame(position);
  
  // Convert forward and up vectors from ENU to ECEF
  // The forward and up vectors from the input are in ENU space
  const forward_enu_cartesian = new Cartesian3(
    cameraPose.forward_enu[0],
    cameraPose.forward_enu[1],
    cameraPose.forward_enu[2]
  );
  const up_enu_cartesian = new Cartesian3(
    cameraPose.up_enu[0],
    cameraPose.up_enu[1],
    cameraPose.up_enu[2]
  );
  
  const frustum = new PerspectiveFrustum({
    fov: CesiumMath.toRadians(vfov),
    aspectRatio: Math.tan(CesiumMath.toRadians(hfov) / 2) / Math.tan(CesiumMath.toRadians(vfov) / 2),
    near : 1.0,
    far : 10000000.0
});  
  
  // Transform vectors from ENU to ECEF using the rotation part of the transformation matrix
  const rotationMatrix = Matrix4.getMatrix3(enuToEcefMatrix, new Matrix3());
  
  const direction = Cartesian3.normalize(
    Matrix3.multiplyByVector(
      rotationMatrix,
      forward_enu_cartesian,
      new Cartesian3()
    ),
    new Cartesian3()
  );
  
  const up = Cartesian3.normalize(
    Matrix3.multiplyByVector(
      rotationMatrix,
      up_enu_cartesian,
      new Cartesian3()
    ),
    new Cartesian3()
  );

  // Set the imagery provider to Google Maps Satellite view on load
  useEffect(() => {
    if (viewerRef.current?.cesiumElement) {
      const viewer = viewerRef.current.cesiumElement;
      const layers = viewer.imageryLayers;
      
      // Remove default layer and add Google Maps
      layers.removeAll();
      const googleMapsProvider = new UrlTemplateImageryProvider({
        url: 'https://mt1.google.com/vt/lyrs=s&x={x}&y={y}&z={z}',
        credit: '© Google Maps'
      });
      layers.addImageryProvider(googleMapsProvider);
    }
  }, [viewerRef.current?.cesiumElement]);

//Override the home button to fly to the home camera view
  useEffect(() => {
    if (viewerRef.current?.cesiumElement) {
      const viewer = viewerRef.current.cesiumElement;
      viewer.homeButton.viewModel.command.beforeExecute.addEventListener(
        function(e: any) {
           e.cancel = true;
          viewer.scene.camera.flyTo({
            //This is just the expression for position. But for some reason beyond my understanding if I say
            // destination: position, it doesn't work. 
            destination: Cartesian3.fromDegrees(
              cameraPose.longitude,
              cameraPose.latitude,
              cameraPose.height
            ),
            orientation: {
              direction,up}
          });
        });
    }
  }, [viewerRef.current?.cesiumElement, position, direction, up]);

  // Add image overlay using post-processing
  useEffect(() => {
    if (!viewerRef.current?.cesiumElement || !imageUrl) return;
    
    const viewer = viewerRef.current.cesiumElement;
    const scene = viewer.scene;
    
    console.log('[Image Overlay] Setting up post-processing stage');
    console.log('[Image Overlay] Image URL:', imageUrl);
    
    // Load the image
    const img = new Image();
    img.crossOrigin = 'anonymous';
    img.onload = () => {
      console.log('[Image Overlay] Image loaded, creating post-processing stage');
      
      // GLSL fragment shader for blending the overlay
      const fragmentShader = `
        uniform sampler2D colorTexture;
        uniform sampler2D overlayTexture;
        uniform float alpha;
        uniform float enabled;
        in vec2 v_textureCoordinates;
        
        void main() {
          vec4 sceneColor = texture(colorTexture, v_textureCoordinates);
          vec4 overlayColor = texture(overlayTexture, v_textureCoordinates);
          
          // Blend overlay with scene using alpha, only if enabled
          float effectiveAlpha = alpha * enabled;
          out_FragColor = mix(sceneColor, overlayColor, effectiveAlpha * overlayColor.a);
        }
      `;
      
      // Create post-processing stage
      const overlayStage = new PostProcessStage({
        fragmentShader: fragmentShader,
        uniforms: {
          overlayTexture: img, // Pass the image directly
          alpha: overlayOpacity,
          enabled: overlayEnabled ? 1.0 : 0.0,
        },
      });
      
      overlayStageRef.current = overlayStage;
      scene.postProcessStages.add(overlayStage);
      console.log('[Image Overlay] Post-processing stage added');
    };
    
    img.onerror = (error) => {
      console.error('[Image Overlay] Failed to load image:', error);
    };
    
    img.src = imageUrl;
    
    return () => {
      if (overlayStageRef.current) {
        scene.postProcessStages.remove(overlayStageRef.current);
        overlayStageRef.current = null;
        console.log('[Image Overlay] Post-processing stage removed');
      }
    };
  }, [viewerRef.current?.cesiumElement, imageUrl]);

  // Update overlay uniforms when opacity or enabled state changes
  useEffect(() => {
    if (overlayStageRef.current) {
      overlayStageRef.current.uniforms.alpha = overlayOpacity;
      overlayStageRef.current.uniforms.enabled = overlayEnabled ? 1.0 : 0.0;
      console.log('[Image Overlay] Updated opacity:', overlayOpacity, 'enabled:', overlayEnabled);
    }
  }, [overlayOpacity, overlayEnabled]);


  return (
    <div style={{ display: 'flex', flexDirection: 'column', height: '100%' }}>
      <div style={{ 
        backgroundColor: '#34495e', 
        color: 'white', 
        padding: '0.75rem 1rem', 
        margin: 0, 
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'space-between',
        gap: '1rem'
      }}>
        <h2 style={{ 
          fontSize: '1.1rem', 
          fontWeight: 500,
          margin: 0
        }}>
          Cesium Synthetic View
        </h2>
        
        {/* Navigation buttons */}
        <div style={{
          display: 'flex',
          alignItems: 'center',
          gap: '0.5rem'
        }}>
          {/* First image button */}
          {onFirst && (
            <button
              onClick={onFirst}
              style={{
                width: '32px',
                height: '32px',
                backgroundColor: 'white',
                border: 'none',
                borderRadius: '4px',
                cursor: 'pointer',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                fontSize: '12px',
                fontWeight: 'bold',
                color: '#34495e',
                transition: 'background-color 0.2s',
                boxShadow: '0 1px 3px rgba(0,0,0,0.2)'
              }}
              onMouseEnter={(e) => e.currentTarget.style.backgroundColor = '#f0f0f0'}
              onMouseLeave={(e) => e.currentTarget.style.backgroundColor = 'white'}
              title="First Image"
            >
              |←
            </button>
          )}
          
          {/* Skip backward 10 button */}
          {onSkipBackward10 && (
            <button
              onClick={onSkipBackward10}
              style={{
                width: '32px',
                height: '32px',
                backgroundColor: 'white',
                border: 'none',
                borderRadius: '4px',
                cursor: 'pointer',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                fontSize: '12px',
                fontWeight: 'bold',
                color: '#34495e',
                transition: 'background-color 0.2s',
                boxShadow: '0 1px 3px rgba(0,0,0,0.2)'
              }}
              onMouseEnter={(e) => e.currentTarget.style.backgroundColor = '#f0f0f0'}
              onMouseLeave={(e) => e.currentTarget.style.backgroundColor = 'white'}
              title="Skip Backward 10"
            >
              -10
            </button>
          )}
          
          {/* Previous image button */}
          {onPrevious && (
            <button
              onClick={onPrevious}
              style={{
                width: '32px',
                height: '32px',
                backgroundColor: 'white',
                border: 'none',
                borderRadius: '4px',
                cursor: 'pointer',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                fontSize: '16px',
                fontWeight: 'bold',
                color: '#34495e',
                transition: 'background-color 0.2s',
                boxShadow: '0 1px 3px rgba(0,0,0,0.2)'
              }}
              onMouseEnter={(e) => e.currentTarget.style.backgroundColor = '#f0f0f0'}
              onMouseLeave={(e) => e.currentTarget.style.backgroundColor = 'white'}
              title="Previous Image (Ctrl + ←)"
            >
              ←
            </button>
          )}
          
          {/* Next image button */}
          {onNext && (
            <button
              onClick={onNext}
              style={{
                width: '32px',
                height: '32px',
                backgroundColor: 'white',
                border: 'none',
                borderRadius: '4px',
                cursor: 'pointer',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                fontSize: '16px',
                fontWeight: 'bold',
                color: '#34495e',
                transition: 'background-color 0.2s',
                boxShadow: '0 1px 3px rgba(0,0,0,0.2)'
              }}
              onMouseEnter={(e) => e.currentTarget.style.backgroundColor = '#f0f0f0'}
              onMouseLeave={(e) => e.currentTarget.style.backgroundColor = 'white'}
              title="Next Image (Ctrl + →)"
            >
              →
            </button>
          )}
          
          {/* Skip forward 10 button */}
          {onSkipForward10 && (
            <button
              onClick={onSkipForward10}
              style={{
                width: '32px',
                height: '32px',
                backgroundColor: 'white',
                border: 'none',
                borderRadius: '4px',
                cursor: 'pointer',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                fontSize: '12px',
                fontWeight: 'bold',
                color: '#34495e',
                transition: 'background-color 0.2s',
                boxShadow: '0 1px 3px rgba(0,0,0,0.2)'
              }}
              onMouseEnter={(e) => e.currentTarget.style.backgroundColor = '#f0f0f0'}
              onMouseLeave={(e) => e.currentTarget.style.backgroundColor = 'white'}
              title="Skip Forward 10"
            >
              +10
            </button>
          )}
          
          {/* Last image button */}
          {onLast && (
            <button
              onClick={onLast}
              style={{
                width: '32px',
                height: '32px',
                backgroundColor: 'white',
                border: 'none',
                borderRadius: '4px',
                cursor: 'pointer',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                fontSize: '12px',
                fontWeight: 'bold',
                color: '#34495e',
                transition: 'background-color 0.2s',
                boxShadow: '0 1px 3px rgba(0,0,0,0.2)'
              }}
              onMouseEnter={(e) => e.currentTarget.style.backgroundColor = '#f0f0f0'}
              onMouseLeave={(e) => e.currentTarget.style.backgroundColor = 'white'}
              title="Last Image"
            >
              →|
            </button>
          )}
          
          {/* Image counter */}
          {currentIndex !== undefined && totalImages !== undefined && (
            <div style={{
              fontSize: '0.8rem',
              color: 'rgba(255,255,255,0.8)',
              marginLeft: '0.5rem'
            }}>
              {currentIndex + 1} / {totalImages}
            </div>
          )}
        </div>
      </div>
      <div style={{ flex: 1, position: 'relative', backgroundColor: '#000' }}>
        {<Viewer
          ref={viewerRef}
            full
          baseLayerPicker={true}
          geocoder={false}
          homeButton={true}
          sceneModePicker={false}
          navigationHelpButton={false}
          animation={false}
          timeline={false}
          fullscreenButton={true}
          vrButton={false}
          infoBox={false}
          selectionIndicator={false}
          shouldAnimate={true}
          style={{ width: '100%', height: '100%' }}
          terrainProvider={terrainProvider}
          >
          <ScreenSpaceCameraController
            enableRotate={true}
            enableTilt={true}
            enableLook={true}
            inertiaSpin={0}
            inertiaTranslate={0}
            inertiaZoom={0}
          />
          <Camera
            position={position}
            direction={direction}
            up={up}
            frustum={frustum}
          />
          
          {/* Render GCP markers */}
          {gcps.map((gcp, index) => {
            if (!gcp.terrainPoint) return null;
            
            const markerPosition = Cartesian3.fromDegrees(
              gcp.terrainPoint.longitude,
              gcp.terrainPoint.latitude,
              gcp.terrainPoint.height
            );
            
            // Get marker color
            const colorHex = getMarkerColor(index);
            
            return (
              <Entity
                key={gcp.id}
                position={markerPosition}
                properties={{
                  gcpIndex: index,
                  gcpId: gcp.id
                }}
                billboard={{
                  image: createMarkerCanvas(index + 1, colorHex, gcp.isPaired, false),
                  scale: 1.0,
                  verticalOrigin: 0, // CENTER
                  horizontalOrigin: 0, // CENTER
                  disableDepthTestDistance: Number.POSITIVE_INFINITY,
                  heightReference: 0, // NONE
                  show: !(hoveredGCP && hoveredGCP.gcp.id === gcp.id), // Hide when hovered
                }}
              />
            );
          })}
          
          {/* Ghost marker for hovered GCP */}
          {hoveredGCP && hoveredGCP.gcp.backprojected_point && (() => {
            // Debug: Log the positions
            console.log('Ghost marker positions:');
            console.log('Original GCP:', {
              lon: hoveredGCP.gcp.terrainPoint?.longitude,
              lat: hoveredGCP.gcp.terrainPoint?.latitude,
              height: hoveredGCP.gcp.terrainPoint?.height
            });
            console.log('Backprojected point:', {
              lon: hoveredGCP.gcp.backprojected_point.longitude,
              lat: hoveredGCP.gcp.backprojected_point.latitude,
              height: hoveredGCP.gcp.backprojected_point.height
            });
            console.log('Difference:', {
              lon: hoveredGCP.gcp.backprojected_point.longitude - (hoveredGCP.gcp.terrainPoint?.longitude || 0),
              lat: hoveredGCP.gcp.backprojected_point.latitude - (hoveredGCP.gcp.terrainPoint?.latitude || 0),
              height: hoveredGCP.gcp.backprojected_point.height - (hoveredGCP.gcp.terrainPoint?.height || 0)
            });
            
            return (
              <Entity
                key={`ghost-hover-${hoveredGCP.gcp.id}`}
                position={Cartesian3.fromDegrees(
                  hoveredGCP.gcp.backprojected_point.longitude,
                  hoveredGCP.gcp.backprojected_point.latitude,
                  hoveredGCP.gcp.backprojected_point.height
                )}
                billboard={{
                  image: createMarkerCanvas(hoveredGCP.index, getMarkerColor(hoveredGCP.index), true, true),
                  scale: 1.0,
                  verticalOrigin: 0,
                  horizontalOrigin: 0,
                  disableDepthTestDistance: Number.POSITIVE_INFINITY,
                  heightReference: 0,
                }}
              />
            );
          })()}
          
        </Viewer>}
        
        {/* Info panel hidden for now */}
        {/* <div style={{
          position: 'absolute',
          bottom: 0,
          left: 0,
          right: 0,
          backgroundColor: 'rgba(0, 0, 0, 0.8)',
          color: 'white',
          padding: '0.75rem',
          fontSize: '0.8rem',
          lineHeight: 1.4,
          pointerEvents: 'none',
        }}>
          <div>Position: {cameraPose.longitude.toFixed(6)}, {cameraPose.latitude.toFixed(6)}</div>
          <div>Height: {(cameraPose.height + heightAdjust).toFixed(2)}m AMSL</div>
          <div>
            Orientation: H:{(cameraPose.heading + headingAdjust).toFixed(1)}° 
            P:{(cameraPose.pitch + pitchAdjust).toFixed(1)}° 
            R:{cameraPose.roll.toFixed(1)}°
          </div>
          <div>FOV: H:{hfov.toFixed(1)}° V:{vfov.toFixed(1)}°</div>
          {(headingAdjust !== 0 || pitchAdjust !== 0 || heightAdjust !== 0) && (
            <div style={{ color: '#ffeb3b', marginTop: '0.25rem' }}>
              Adjustments: Hdg:{headingAdjust > 0 ? '+' : ''}{headingAdjust.toFixed(1)}° 
              Pitch:{pitchAdjust > 0 ? '+' : ''}{pitchAdjust.toFixed(1)}° 
              Alt:{heightAdjust > 0 ? '+' : ''}{heightAdjust.toFixed(1)}m
              (Press R to reset)
            </div>
          )}
          <div style={{ marginTop: '0.25rem', fontSize: '0.75rem', opacity: 0.8 }}>
            Controls: ← → (Heading) ↑ ↓ (Pitch) A/Z (Height) R (Reset)
          </div>
        </div> */}
      </div>
    </div>
  );
};

export default CesiumPane;

