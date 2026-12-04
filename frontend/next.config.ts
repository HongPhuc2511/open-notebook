
import type { NextConfig } from "next";

// Allow configurable LAN and tunnel hostnames for development.
const allowedDevOrigins = (process.env.NEXT_ALLOWED_DEV_ORIGINS || "")
  .split(",")
  .map((s) => s.trim())
  .filter(Boolean);

const nextConfig: NextConfig = {
  // Enable standalone output for optimized Docker deployment
  output: "standalone",

  // Allow LAN and Cloudflare Tunnel hostnames
  ...(allowedDevOrigins.length > 0 ? { allowedDevOrigins } : {}),

  // Experimental features
  experimental: {
    proxyClientMaxBodySize: "100mb",
  } as NextConfig["experimental"],

  // API Rewrites: Proxy /api/* requests to FastAPI backend
  async rewrites() {
    const internalApiUrl =
      process.env.INTERNAL_API_URL || "http://localhost:5055";

    console.log(
      `[Next.js Rewrites] Proxying /api/* to ${internalApiUrl}/api/*`
    );

    return [
      {
        source: "/api/:path*",
        destination: `${internalApiUrl}/api/:path*`,
      },
    ];
  },

  // Redirect legacy credentials route to Models
  async redirects() {
    return [
      {
        source: "/settings/api-keys",
        destination: "/settings/models",
        permanent: true,
      },
    ];
  },
};

export default nextConfig;
