<script setup lang="ts">
import { SidebarItem, sidebarCollapsedKey } from "frappe-ui"
import { computed, defineAsyncComponent, inject, ref } from "vue"

import { agentAccess, refreshAgentAccess } from "@/data/agents"

import { logoForName } from "./agentGuides"
import AgentLogo from "./AgentLogo.vue"
import type { AgentLogoId } from "./agentLogos"

// Loaded on first open: most visits never open it.
const AgentsDialog = defineAsyncComponent(() => import("./AgentsDialog.vue"))

const SUGGESTED: AgentLogoId[] = ["claude", "openai", "cursor"]
const MAX_LOGOS = 3

const isCollapsed = inject(
	sidebarCollapsedKey,
	computed(() => false),
)

const open = ref(false)
const mounted = ref(false)
function openDialog() {
	mounted.value = true
	open.value = true
}

const agents = computed(() => agentAccess.value?.agents ?? [])
const connected = computed(() => agents.value.length > 0)
const label = computed(() => (connected.value ? __("Agents") : __("Connect your agent")))
const logos = computed(() => {
	if (!connected.value) return SUGGESTED
	const known = new Set(agents.value.map((agent) => logoForName(agent.name)))
	return [...known].slice(0, MAX_LOGOS)
})

refreshAgentAccess()
</script>

<template>
	<template v-if="agentAccess?.enabled">
		<SidebarItem v-if="isCollapsed" :label="label" icon="lucide-plug" :on-click="openDialog" />
		<button
			v-else
			class="agents-button flex h-[34px] w-full items-center gap-2 rounded-5 bg-surface-elevation-1 px-2.5 text-left text-sm font-medium text-ink-gray-8 shadow-sm ring-1 ring-outline-gray-1 focus-visible:outline-none focus-visible:focus-ring"
			@click="openDialog"
		>
			<span class="flex -space-x-1.5" aria-hidden="true">
				<span
					v-for="logo in logos"
					:key="logo"
					class="grid size-5 place-items-center rounded-2 bg-surface-elevation-3 ring-1 ring-outline-gray-2"
				>
					<AgentLogo :logo="logo" class="size-3" />
				</span>
			</span>
			<span class="min-w-0 flex-1 truncate">{{ label }}</span>
			<span class="lucide-chevron-right size-3.5 text-ink-gray-5" aria-hidden="true" />
		</button>
		<AgentsDialog v-if="mounted" v-model:open="open" />
	</template>
</template>

<style scoped>
.agents-button {
	transition:
		transform 160ms cubic-bezier(0.23, 1, 0.32, 1),
		background-color 150ms ease;
}
.agents-button:active {
	transform: scale(0.98);
}
@media (hover: hover) and (pointer: fine) {
	.agents-button:hover {
		background-color: var(--surface-gray-1);
	}
}
@media (prefers-reduced-motion: reduce) {
	.agents-button:active {
		transform: none;
	}
}
</style>
