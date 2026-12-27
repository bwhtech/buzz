<script lang="ts">
// The files the connect screen uses. Inlined, so a mark drawn in currentColor holds in dark mode.
const FILES = import.meta.glob<string>("@public/images/mcp_apps/*.svg", {
	query: "?raw",
	import: "default",
	eager: true,
})
const MARKS = Object.fromEntries(
	Object.entries(FILES).map(([path, svg]) => [path.split("/").at(-1)!.replace(".svg", ""), svg]),
)
</script>

<script setup lang="ts">
/** The mark of a known app, or the plain MCP one. */
defineProps<{ logo: string | null }>()
</script>

<template>
	<span
		class="block shrink-0 text-ink-gray-8 [&>svg]:size-full"
		aria-hidden="true"
		v-html="MARKS[logo ?? 'mcp'] ?? MARKS.mcp"
	/>
</template>
