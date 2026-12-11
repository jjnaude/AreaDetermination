/**
 * GPS Data Loader Utility
 * Loads and parses GPS coordinate data from the GPS file
 */

export const loadImageData = async () => {
  try {
    // Load GPS data
    const response = await fetch('/data/gps.txt');
    if (!response.ok) {
      throw new Error('Failed to load GPS data');
    }
    const gpsText = await response.text();
    
    // Parse GPS data
    const lines = gpsText.trim().split('\n').filter(line => line.trim());
    const imageData = [];
    
    for (const line of lines) {
      const parts = line.split(',').map(part => part.trim());
      if (parts.length >= 4) {
        const [filename, lon, lat, height] = parts;
        console.log(`Parsing line: ${line}`);
        console.log(`Parts: filename="${filename}", lon="${lon}", lat="${lat}", height="${height}"`);
        console.log(`Parsed: lon=${parseFloat(lon)}, lat=${parseFloat(lat)}`);
        
        imageData.push({
          filename: filename,
          latitude: parseFloat(lat),
          longitude: parseFloat(lon),
          height: parseFloat(height),
          imagePath: `/images/${filename}`
        });
      }
    }
    
    console.log('Loaded image data:', imageData);
    return imageData;
    
  } catch (error) {
    console.error('Error loading image data:', error);
    // Fallback: create mock data for testing
    return [
      {
        filename: 'Sango_R_A__08170_D3_04092024.JPG',
        latitude: -20.17221771,
        longitude: 32.15570835,
        height: 873.43,
        imagePath: '/images/Sango_R_A__08170_D3_04092024.JPG'
      },
      {
        filename: 'Sango_L_B__08206_D3_04092024.JPG',
        latitude: -20.17221771,
        longitude: 32.15570835,
        height: 873.43,
        imagePath: '/images/Sango_L_B__08206_D3_04092024.JPG'
      }
    ];
  }
};

