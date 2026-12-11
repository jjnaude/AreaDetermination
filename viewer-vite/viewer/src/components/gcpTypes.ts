export interface ImagePoint {
  x: number;
  y: number;
}

export interface TerrainPoint {
  longitude: number;
  latitude: number;
  height: number;
}

export interface GCP {
  id: string;
  imagePoint: ImagePoint | null;
  terrainPoint: TerrainPoint | null;
  isPaired: boolean;
  // Optional accuracy fields from optimization
  projected_pixel?: ImagePoint;      // Where the 3D world point projects to given current camera pose
  backprojected_point?: TerrainPoint; // 3D position where pixel ray intersects height plane
}

export type GCPMode = 'none' | 'adding-image' | 'adding-terrain';

