import { resolve } from "node:path"

import { defineConfig } from "vite"
import { viteSingleFile } from "vite-plugin-singlefile"

// One card per build: the single-file plugin inlines everything into one HTML file,
// which MCP Apps hosts load in a sandbox that blocks every outside request.
const card = process.env.CARD
if (!card) throw new Error("Set CARD to the card folder under src/, such as CARD=event")

export default defineConfig({
	root: resolve(__dirname, "src", card),
	plugins: [viteSingleFile()],
	build: {
		outDir: resolve(__dirname, "../buzz/mcp/cards"),
		emptyOutDir: false,
		// The polyfill fetches preloaded modules; a single inlined file has none.
		modulePreload: { polyfill: false },
		rollupOptions: { input: resolve(__dirname, "src", card, `${card}.html`) },
	},
})
