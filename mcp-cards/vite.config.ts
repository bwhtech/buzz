import { resolve } from "node:path"

import { defineConfig } from "vite"
import { viteSingleFile } from "vite-plugin-singlefile"

// Single unified card: vite-plugin-singlefile inlines everything into one HTML file,
// which MCP Apps hosts load in a sandbox that blocks every outside request.
export default defineConfig({
	root: resolve(__dirname, "src/card"),
	plugins: [viteSingleFile()],
	build: {
		outDir: resolve(__dirname, "../buzz/mcp/cards"),
		emptyOutDir: true,
		// The polyfill fetches preloaded modules; a single inlined file has none.
		modulePreload: { polyfill: false },
		rollupOptions: { input: resolve(__dirname, "src/card/card.html") },
	},
})
