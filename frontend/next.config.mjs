/** @type {import('next').NextConfig} */
const backend = process.env.BACKEND_API_URL?.replace(/\/$/, "");

const nextConfig = {
  reactStrictMode: true,
  async rewrites() {
    // Vercel/Next server proxies API calls to the persistent FastAPI service.
    // The browser uses same-origin /api URLs and never calls localhost.
    if (!backend) return [];
    return [{ source: "/api/:path*", destination: `${backend}/api/:path*` }];
  },
};
export default nextConfig;
