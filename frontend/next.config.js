/** @type {import('next').NextConfig} */
const nextConfig = {
  // Proxy all /api/v1/* requests to the backend
  // This avoids CORS entirely — browser talks to Next.js, Next.js talks to FastAPI
  async rewrites() {
    const backendUrl = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
    return [
      {
        source: "/api/v1/:path*",
        destination: `${backendUrl}/api/v1/:path*`,
      },
    ];
  },
};

module.exports = nextConfig;
