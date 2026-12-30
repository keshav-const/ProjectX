import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // Standalone output only for the hosted acceptance image.
  output: process.env.PROJECTX_STANDALONE_BUILD === "1" ? "standalone" : undefined,
};

export default nextConfig;
