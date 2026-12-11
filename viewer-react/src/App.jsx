import React from 'react';
import './App.css';

function App() {
  return (
    <div className="container">
      <div className="header">
        <h1>Sango Aerial Image Viewer</h1>
        <div className="controls">
          <label>Test App</label>
        </div>
      </div>

      <div className="main-content">
        <div style={{ padding: '2rem', textAlign: 'center' }}>
          <h2>React App is Working!</h2>
          <p>If you can see this, the basic React setup is working.</p>
        </div>
      </div>

      <div className="footer">
        <div className="status">Ready</div>
      </div>
    </div>
  );
}

export default App;