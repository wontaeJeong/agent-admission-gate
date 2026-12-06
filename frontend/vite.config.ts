import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";
import { devPorts } from "./devPorts.ts";

export default defineConfig(({ command }) => {
  const config = {
    plugins: [react(), tailwindcss()],
    build: { chunkSizeWarningLimit: 1000 },
  };
  if (command !== "serve") return config;

  const ports = devPorts();
  const target = `http://127.0.0.1:${ports.api}`;
  return {
    ...config,
    server: {
      port: ports.web,
      strictPort: true,
      proxy: { "/api": target, "/mcp": target, "/sso": target },
    },
  };
});
