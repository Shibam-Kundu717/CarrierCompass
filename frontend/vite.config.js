import { defineConfig, loadEnv } from 'vite'; import react from '@vitejs/plugin-react';
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '');
  return {
  plugins:[react()],
  // Keep browser requests same-origin so VS Code/devcontainer forwarded ports
  // do not send API calls to the browser's localhost by mistake.
  server:{port:5173, proxy:{'/api':{target:env.VITE_BACKEND_URL||'http://127.0.0.1:8000',changeOrigin:true}}},
  build:{chunkSizeWarningLimit:750,rollupOptions:{output:{manualChunks(id){
    if(id.includes('node_modules/three/')) return 'three-core';
    if(id.includes('node_modules/@react-three/drei/')) return 'three-drei';
    if(id.includes('node_modules/@react-three/fiber/')) return 'three-fiber';
  }}}}
  };
});
