import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

const SENSITIVE_AUTH_PATHS = ['/login', '/register', '/forgot-password', '/reset-password'];

function equityLensSecurityHeadersPlugin() {
  const applyHeaders = (req, res, next) => {
    res.setHeader('X-Content-Type-Options', 'nosniff');
    res.setHeader('X-Frame-Options', 'DENY');
    const urlPath = (req.url || '/').split('?')[0].split('#')[0];
    const isSensitiveAuthRoute = SENSITIVE_AUTH_PATHS.some(
      (p) => urlPath === p || urlPath.startsWith(`${p}/`)
    );
    if (isSensitiveAuthRoute) {
      res.setHeader('Referrer-Policy', 'no-referrer');
      res.setHeader('Cache-Control', 'no-store, no-cache, must-revalidate');
      res.setHeader('Pragma', 'no-cache');
    } else {
      res.setHeader('Referrer-Policy', 'strict-origin-when-cross-origin');
    }
    next();
  };

  return {
    name: 'equitylens-security-headers',
    configureServer(server) {
      server.middlewares.use(applyHeaders);
    },
    configurePreviewServer(server) {
      server.middlewares.use(applyHeaders);
    },
  };
}

// https://vite.dev/config/
export default defineConfig({
  plugins: [react(), equityLensSecurityHeadersPlugin()],
  server: {
    port: 5173,
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
        secure: false,
      }
    }
  },
  preview: {
    port: 4173,
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
        secure: false,
      }
    }
  }
})
