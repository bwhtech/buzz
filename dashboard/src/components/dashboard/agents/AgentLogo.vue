<script setup lang="ts">
import { AGENT_LOGOS, type AgentLogoId } from "./agentLogos"

defineProps<{ logo: AgentLogoId }>()

// Marks that are black or white by design take the text color, so they hold in dark mode.
const BRAND_COLORS: Partial<Record<AgentLogoId, string>> = {
	claude: "#D97757",
	claudecode: "#D97757",
	vscode: "#1F8AD2",
	gemini: "#8E75B2",
}
</script>

<template>
	<svg
		viewBox="0 0 24 24"
		class="shrink-0 text-ink-gray-8"
		fill="currentColor"
		:style="{ color: BRAND_COLORS[logo] }"
		aria-hidden="true"
	>
		<path :d="AGENT_LOGOS[logo]" />
	</svg>
</template>
