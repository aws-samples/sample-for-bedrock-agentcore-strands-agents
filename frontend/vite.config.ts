import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

// https://vite.dev/config/
export default defineConfig({
  plugins: [
    react(),
    tailwindcss(),
    // Custom plugin to handle DCV SDK resource requests
    {
      name: 'dcv-resource-redirect',
      configureServer(server) {
        server.middlewares.use((req, _res, next) => {
          // Check if this is a DCV resource request from a nested route
          // Match any path containing /dcvjs/ but not already starting with /dcv-sdk/
          if (req.url && req.url.includes('/dcvjs/') && !req.url.startsWith('/dcv-sdk/')) {
            // Extract the dcvjs path (including everything after /dcvjs/)
            const match = req.url.match(/\/dcvjs\/(.+)/);
            if (match) {
              const resourcePath = match[1];
              // Redirect to the correct path under /dcv-sdk/
              const newUrl = `/dcv-sdk/dcvjs/${resourcePath}`;
              console.log(`[DCV Resource Redirect] ${req.url} -> ${newUrl}`);
              req.url = newUrl;
            }
          }
          next();
        });
      }
    }
  ],
})
