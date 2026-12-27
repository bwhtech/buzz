<script setup lang="ts">
import { computed, defineAsyncComponent, ref } from "vue"

import { agentAccess, connectedAgents, refreshAgentAccess } from "@/data/agents"

import AgentLogo from "./AgentLogo.vue"

// Loaded on first open: most visits never open it.
const AgentsDialog = defineAsyncComponent(() => import("./AgentsDialog.vue"))

const SUGGESTED = ["claude", "chatgpt", "cursor"]
const MAX_LOGOS = 3

const open = ref(false)
const mounted = ref(false)
function openDialog() {
	mounted.value = true
	open.value = true
}

const connected = computed(() => connectedAgents.value.length > 0)
const label = computed(() => (connected.value ? __("Agents") : __("Connect your agent")))
const logos = computed(() => {
	if (!connected.value) return SUGGESTED
	const known = new Set(connectedAgents.value.map((agent) => agent.logo ?? "mcp"))
	return [...known].slice(0, MAX_LOGOS)
})

refreshAgentAccess()
</script>

<template>
	<template v-if="agentAccess?.enabled">
		<button
			class="flex h-[34px] w-full items-center gap-2 rounded-5 bg-surface-elevation-1 px-2.5 text-left text-sm font-medium text-ink-gray-8 shadow-sm ring-1 ring-outline-gray-1 transition-[background-color,transform] duration-150 ease-out hover:bg-surface-gray-1 active:scale-[0.98] motion-reduce:active:scale-100 focus-visible:outline-none focus-visible:focus-ring"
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
