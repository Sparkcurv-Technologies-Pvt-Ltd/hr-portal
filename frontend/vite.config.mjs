import { fileURLToPath } from "node:url";
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Replaces craco. Environment variables keep their old names (REACT_APP_BACKEND_URL), read from frontend/.env or the shell.
export default defineConfig(() => {
  return {
    plugins: [react()],
    resolve: { alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) } },
    envPrefix: "REACT_APP_",   // keeps the old variable name working in frontend/.env and in the shell
    server: { port: Number(process.env.PORT) || 3000, open: false },
    // Same folder as before, so the nginx config and deploy steps do not change
    build: { outDir: "build", emptyOutDir: true, sourcemap: false },
  };
});
