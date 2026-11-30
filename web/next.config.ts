import { existsSync, readFileSync } from "node:fs";
import { join } from "node:path";
import type { NextConfig } from "next";

// 내 PC 에서는 프로젝트 맨 위의 .env.local 에서 공개 키(NEXT_PUBLIC_)만 읽어 온다.
// 비밀 키는 읽지 않는다. 웹 코드에는 공개 키만 쓴다 (.claude/rules/web.md).
// Vercel 에서는 대시보드의 환경 변수를 쓴다.
const rootEnv = join(process.cwd(), "..", ".env.local");
if (existsSync(rootEnv)) {
  for (const raw of readFileSync(rootEnv, "utf8").replace(/^﻿/, "").split(/\r?\n/)) {
    const line = raw.trim();
    if (!line.startsWith("NEXT_PUBLIC_")) continue;
    const at = line.indexOf("=");
    if (at < 0) continue;
    const key = line.slice(0, at).trim();
    const value = line.slice(at + 1).trim().replace(/^["']|["']$/g, "");
    if (value && !process.env[key]) process.env[key] = value;
  }
}

const nextConfig: NextConfig = {
  cacheComponents: true,
  partialPrefetching: true,
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
