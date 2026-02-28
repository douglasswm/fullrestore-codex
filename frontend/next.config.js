/** @type {import('next').NextConfig} */
const nextConfig = {
  // Disable React strict mode to prevent double effect invocation
  reactStrictMode: false,

  // Image optimization settings
  images: {
    remotePatterns: [
      {
        protocol: "https",
        hostname: "avatars.githubusercontent.com",
        port: "",
        pathname: "/**",
      },
      {
        protocol: "https",
        hostname: "github.com",
        port: "",
        pathname: "/**",
      },
    ],
  },

  // Environment variable configuration
  env: {
    NEXT_PUBLIC_API_URL: process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000",
  },

  // Experimental features (serverActions now available by default in Next.js 14)

  // Webpack configuration for specific packages
  webpack: (config) => {
    // Handle canvas package for ASCII diagrams
    config.externals = [...(config.externals || []), { canvas: "canvas" }];
    return config;
  },
};

module.exports = nextConfig;
