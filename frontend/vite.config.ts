import { defineConfig } from "vite";

const demo = process.env.NCE_DEMO === "1";
const proxy = { "/api": {
  target: demo ? "http://127.0.0.1:8017" : "http://127.0.0.1:8000",
  headers: {"X-NCE-Mode":demo ? "demo" : "normal"}
} };
const server = {proxy, ...(demo ? {port: 5177,strictPort:true} : {})};
export default defineConfig({ server, preview:server });
