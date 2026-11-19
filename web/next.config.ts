import type { NextConfig } from "next";
import path from "node:path";

const config: NextConfig = {
  distDir: process.env.MATHCDT_BUILD_DIR || ".next",
  turbopack: { root: path.resolve(__dirname) },
  devIndicators: false,
};

export default config;
