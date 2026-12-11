# Aerial Image Viewer

A React-based viewer application for comparing aerial images with their estimated camera poses using interactive 3D visualization.

## Overview

This application provides a side-by-side view of:
- **Left Pane**: An aerial image displayed using React Leaflet with pan and zoom capabilities
- **Right Pane**: A Cesium 3D globe positioned according to the 6DOF camera pose (latitude, longitude, height, heading, pitch, roll)

## Components

### ViewerApp

The main component that accepts props and creates the dual-pane viewer.

**Props:**
- `imageUrl` (string): URL or path to the aerial image
- `imageName` (string, optional): Display name for the image
- `cameraPose` (CameraPose): 6DOF camera pose parameters

**CameraPose Interface:**
```typescript
interface CameraPose {
  latitude: number;   // Latitude in degrees
  longitude: number;  // Longitude in degrees
  height: number;     // Height above mean sea level (AMSL) in meters
  heading: number;    // Heading in degrees (0 = North, 90 = East)
  pitch: number;      // Pitch in degrees (-90 = straight down, 0 = horizon, 90 = straight up)
  roll: number;       // Roll in degrees
}
```

### ImagePane

Displays an aerial image using React Leaflet for interactive pan and zoom.

### CesiumPane

Displays a 3D globe view using CesiumJS, positioned and oriented according to the camera pose.

## CSV Data Format

The application automatically loads camera pose data from `public/6DOF.csv`. The CSV file should have the following format:

```
filename, longitude, latitude, height, heading, pitch, roll
Sango_R_A__08174_D3_04092024.JPG, 32.15059595, -20.17207471, 887.71, 0, -60, 0
```

Where:
- **filename**: Image filename (must exist in `public/images/`)
- **longitude**: Longitude in degrees
- **latitude**: Latitude in degrees
- **height**: Height above mean sea level (AMSL) in meters
- **heading**: Heading in degrees (0 = North, 90 = East, 180 = South, 270 = West)
- **pitch**: Pitch in degrees (-90 = straight down, 0 = horizon, 90 = straight up)
- **roll**: Roll in degrees

The application will load the **first line** of the CSV file.

## Usage Example

The App component automatically loads data from the CSV file:

```tsx
import ViewerApp from './components/ViewerApp'

function App() {
  // Data is automatically loaded from public/6DOF.csv
  // The first line is parsed and used to configure the viewer
  
  return (
    <ViewerApp 
      imageUrl={imageUrl}      // Loaded from CSV
      imageName={filename}      // Loaded from CSV
      cameraPose={cameraPose}   // Loaded from CSV
    />
  );
}
```

To manually use the ViewerApp component:

```tsx
<ViewerApp 
  imageUrl="/images/my-image.jpg"
  imageName="My Aerial Image"
  cameraPose={{
    latitude: -20.1721,
    longitude: 32.1535,
    height: 880,
    heading: 0,
    pitch: -45,
    roll: 0
  }}
/>
```

## Setup

1. Install dependencies:
```bash
npm install
```

2. Run the development server:
```bash
npm run dev
```

3. Open http://localhost:5173 in your browser

## Dependencies

- React
- Leaflet & React Leaflet - for interactive image viewing
- CesiumJS - for 3D globe visualization
- Vite - for fast development and building

## Notes

- The viewer automatically hot-reloads when you make changes to the code
- Cesium requires a valid Ion access token (already configured)
- The left pane uses a simple coordinate system for the image overlay
- The right pane uses real-world coordinates and terrain data
