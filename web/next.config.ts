import type { NextConfig } from "next";

// Local development: the FastAPI app runs separately (uvicorn on :8000) and /api is
// proxied to it, so the browser sees one origin and the login cookie just works.
// On Vercel both live on the same domain and vercel.json sends /api to FastAPI.
const apiOrigin = process.env.API_ORIGIN ?? (process.env.NODE_ENV === "development" ? "http://127.0.0.1:8000" : undefined);

const nextConfig: NextConfig = {
  reactStrictMode: true,
  async redirects() {
    return [{ source: "/hypotheses", destination: "/listen", permanent: true }];
  },
  async rewrites() {
    return apiOrigin ? [{ source: "/api/:path*", destination: `${apiOrigin}/api/:path*` }] : [];
  },
};

export default nextConfig;
