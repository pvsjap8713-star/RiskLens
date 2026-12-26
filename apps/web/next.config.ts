import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  reactStrictMode: true,
  async rewrites() {
    // On Vercel, root vercel.json routes /api/v1/* directly to the FastAPI backend service.
    // During standalone local `npm run dev`, proxy to local uvicorn on port 8000.
    const devBackend = process.env.DEV_API_ORIGIN || "http://127.0.0.1:8000";
    if (process.env.NODE_ENV === "development" && !process.env.VERCEL) {
      return [
        {
          source: "/api/v1/:path*",
          destination: `${devBackend}/api/v1/:path*`,
        },
      ];
    }
    return [];
  },
};

export default nextConfig;
