// Sango Aerial Image Viewer Application
class SangoViewer {
    constructor() {
        this.cesiumViewer = null;
        this.imageData = [];
        this.currentImageIndex = -1;
        
        // Sango area coordinates (approximate center)
        this.sangoCenter = {
            longitude: 32.1535,
            latitude: -20.1721,
            height: 880
        };
        
        this.init();
    }
    
     async init() {
         try {
             await this.loadImageData();
             await this.initializeCesium();
             this.setupEventListeners();
             this.updateStatus('Initialized successfully');
         } catch (error) {
             console.error('Initialization error:', error);
             this.updateStatus('Error: ' + error.message);
         }
     }
    
    async loadImageData() {
        try {
            // Load GPS data
            const response = await fetch('data/gps.txt');
            if (!response.ok) {
                throw new Error('Failed to load GPS data');
            }
            const gpsText = await response.text();
            
            // Parse GPS data
            const lines = gpsText.trim().split('\n').filter(line => line.trim());
            this.imageData = [];
            
             for (const line of lines) {
                 const parts = line.split(',').map(part => part.trim());
                 if (parts.length >= 4) {
                     const [filename, lon, lat, height] = parts;
                     console.log(`Parsing line: ${line}`);
                     console.log(`Parts: filename="${filename}", lon="${lon}", lat="${lat}", height="${height}"`);
                     console.log(`Parsed: lon=${parseFloat(lon)}, lat=${parseFloat(lat)}`);
                     this.imageData.push({
                         filename: filename,
                         latitude: parseFloat(lat),
                         longitude: parseFloat(lon),
                         height: parseFloat(height),
                         imagePath: `images/${filename}`
                     });
                 }
             }
            
            console.log('Loaded image data:', this.imageData);
            this.populateImageSelector();
            
        } catch (error) {
            console.error('Error loading image data:', error);
            // Fallback: create mock data for testing
            this.createMockData();
        }
    }
    
     createMockData() {
         // Mock data for testing when GPS file is not available
         this.imageData = [
             {
                 filename: 'Sango_R_A__08170_D3_04092024.JPG',
                 latitude: 32.15570835,
                 longitude: -20.17221771,
                 height: 873.43,
                 imagePath: 'images/Sango_R_A__08170_D3_04092024.JPG'
             },
             {
                 filename: 'Sango_L_B__08206_D3_04092024.JPG',
                 latitude: 32.15570835,
                 longitude: -20.17221771,
                 height: 873.43,
                 imagePath: 'images/Sango_L_B__08206_D3_04092024.JPG'
             }
         ];
         this.populateImageSelector();
     }
    
    populateImageSelector() {
        const select = document.getElementById('imageSelect');
        select.innerHTML = '';
        
        if (this.imageData.length === 0) {
            select.innerHTML = '<option value="">No images found</option>';
            return;
        }
        
        this.imageData.forEach((image, index) => {
            const option = document.createElement('option');
            option.value = index;
            option.textContent = image.filename;
            select.appendChild(option);
        });
        
        // Select first image by default
        if (this.imageData.length > 0) {
            select.value = '0';
            this.selectImage(0);
        }
    }
    
     async initializeCesium() {
         try {
             // Configure CesiumJS
             // Token is set in config.js (gitignored); copy config.example.js to config.js
             Cesium.Ion.defaultAccessToken = window.CESIUM_ION_TOKEN || 'YOUR_ACCESS_TOKEN_HERE';
             
             // Create Cesium viewer with simpler configuration first
             this.cesiumViewer = new Cesium.Viewer('cesiumContainer', {
                 terrainProvider: await Cesium.createWorldTerrainAsync(),
                 baseLayerPicker: false,
                 geocoder: false,
                 homeButton: false,
                 sceneModePicker: false,
                 navigationHelpButton: false,
                 animation: false,
                 timeline: false,
                 fullscreenButton: false,
                 vrButton: false
             });
             
             // Set initial view to Sango area
             this.cesiumViewer.camera.setView({
                 destination: Cesium.Cartesian3.fromDegrees(
                     this.sangoCenter.longitude,
                     this.sangoCenter.latitude,
                     this.sangoCenter.height + 1000
                 ),
                 orientation: {
                     heading: 0.0,
                     pitch: Cesium.Math.toRadians(-45), // 45-degree angle to nadir
                     roll: 0.0
                 }
             });
             
             // Allow some camera controls for now
             this.cesiumViewer.scene.screenSpaceCameraController.enableRotate = true;
             this.cesiumViewer.scene.screenSpaceCameraController.enableTilt = true;
             this.cesiumViewer.scene.screenSpaceCameraController.enableLook = true;
             
             // Update the info display
             this.updateCesiumInfo({
                 latitude: this.sangoCenter.latitude,
                 longitude: this.sangoCenter.longitude,
                 height: this.sangoCenter.height
             });
             
             console.log('Cesium viewer initialized successfully');
         } catch (error) {
             console.error('Cesium initialization error:', error);
             // Fallback: create viewer without terrain
             this.cesiumViewer = new Cesium.Viewer('cesiumContainer', {
                 baseLayerPicker: false,
                 geocoder: false,
                 homeButton: false,
                 sceneModePicker: false,
                 navigationHelpButton: false,
                 animation: false,
                 timeline: false,
                 fullscreenButton: false,
                 vrButton: false
             });
             
             this.cesiumViewer.camera.setView({
                 destination: Cesium.Cartesian3.fromDegrees(
                     this.sangoCenter.longitude,
                     this.sangoCenter.latitude,
                     this.sangoCenter.height + 1000
                 )
             });
             
             this.updateStatus('Cesium initialized (fallback mode - no terrain)');
         }
     }
    
    setupEventListeners() {
        const imageSelect = document.getElementById('imageSelect');
        const refreshButton = document.getElementById('refreshViewer');
        
        imageSelect.addEventListener('change', (e) => {
            const index = parseInt(e.target.value);
            if (!isNaN(index) && index >= 0) {
                this.selectImage(index);
            }
        });
        
        refreshButton.addEventListener('click', () => {
            this.refreshCesiumView();
        });
    }
    
    selectImage(index) {
        if (index < 0 || index >= this.imageData.length) {
            return;
        }
        
        this.currentImageIndex = index;
        const imageData = this.imageData[index];
        
        // Update aerial image display
        this.updateAerialImage(imageData);
        
        // Update Cesium camera position
        this.updateCesiumCamera(imageData);
        
        this.updateStatus(`Selected: ${imageData.filename}`);
    }
    
    updateAerialImage(imageData) {
        const imageElement = document.getElementById('aerialImage');
        const imageName = document.getElementById('imageName');
        const imageGPS = document.getElementById('imageGPS');
        const imageDimensions = document.getElementById('imageDimensions');
        
        // Set image source
        imageElement.src = imageData.imagePath;
         imageElement.onload = () => {
             // Update image info
             imageName.textContent = imageData.filename;
             imageGPS.textContent = `GPS: ${imageData.longitude.toFixed(6)}, ${imageData.latitude.toFixed(6)}`;
             imageDimensions.textContent = `Dimensions: ${imageElement.naturalWidth} × ${imageElement.naturalHeight}`;
         };
        
        imageElement.onerror = () => {
            imageName.textContent = 'Error loading image';
            imageGPS.textContent = '';
            imageDimensions.textContent = '';
        };
    }
    
     updateCesiumCamera(imageData) {
         if (!this.cesiumViewer) {
             return;
         }
         
         // Position camera at GPS location with nadir view
         // Use AMSL height from GPS data
         const cameraHeight = imageData.height; // This is AMSL height from GPS
         
         this.cesiumViewer.camera.setView({
             destination: Cesium.Cartesian3.fromDegrees(
                 imageData.longitude,
                 imageData.latitude,
                 cameraHeight-544
             ),
             orientation: {
                 heading: 180.0,
                 pitch: Cesium.Math.toRadians(-20), // 45-degree angle to nadir
                 roll: 0.0
             }
         });
         
         // Update Cesium info display
         this.updateCesiumInfo(imageData);
     }
    
    updateCesiumInfo(imageData) {
        const cesiumPosition = document.getElementById('cesiumPosition');
        const cesiumHeight = document.getElementById('cesiumHeight');
        const cesiumTerrain = document.getElementById('cesiumTerrain');
        
        cesiumPosition.textContent = `Camera Position: ${imageData.longitude.toFixed(6)}, ${imageData.latitude.toFixed(6)}`;
        cesiumHeight.textContent = `Height: ${imageData.height.toFixed(2)}m`;
        cesiumTerrain.textContent = 'Terrain: World Terrain (Cesium Ion)';
    }
    
    refreshCesiumView() {
        if (this.currentImageIndex >= 0 && this.cesiumViewer) {
            const imageData = this.imageData[this.currentImageIndex];
            this.updateCesiumCamera(imageData);
            this.updateStatus('Cesium view refreshed');
        }
    }
    
    updateStatus(message) {
        const statusElement = document.getElementById('status');
        statusElement.textContent = message;
        console.log('Status:', message);
    }
}

// Initialize the application when the page loads
document.addEventListener('DOMContentLoaded', () => {
    console.log('Initializing Sango Viewer...');
    window.sangoViewer = new SangoViewer();
});
