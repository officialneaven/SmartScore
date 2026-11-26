const backend = process.env.SCORELOCAL_BACKEND_URL || 'http://127.0.0.1:8765';

/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  async rewrites() {
    return [
      {
        source: '/api/:path*',
        destination: `${backend}/api/:path*`,
      },
      {
        source: '/workstation',
        destination: `${backend}/`,
      },
      {
        source: '/static/assets/:path*',
        destination: `${backend}/static/assets/:path*`,
      },
    ];
  },
};

module.exports = nextConfig;
