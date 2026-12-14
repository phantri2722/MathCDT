import type { NextConfig } from "next";
import path from "node:path";

const config: NextConfig = {
  distDir: process.env.MATHCDT_BUILD_DIR || ".next",
  allowedDevOrigins: ["127.0.0.1"],
  turbopack: { root: path.resolve(__dirname) },
  devIndicators: false,
};

export default config;
