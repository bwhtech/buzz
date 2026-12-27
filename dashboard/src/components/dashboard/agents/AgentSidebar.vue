<script setup lang="ts">
import { SidebarItem } from "frappe-ui"
import { computed, useTemplateRef } from "vue"

import type { ConnectedAgent } from "@/data/agents"

import { agentOptions, type AgentId } from "./agentGuides"
import AgentLogo from "./AgentLogo.vue"

const props = defineProps<{
	agents: ConnectedAgent[]
	connectedName: string | null
	guideId: AgentId
}>()
const emit = defineEmits<{ connected: [name: string]; guide: [id: AgentId] }>()

interface Row {
	key: string
	label: string
	logo?: string | null
	connected?: boolean
	// A row without one is a heading.
	select?: () => void
}

// One list, so that when an agent joins or leaves, every row below it moves together.
const rows = computed<Row[]>(() => {
	const guides = agentOptions().map(({ id, name, logo }) => ({
		key: `guide:${id}`,
		label: name,
		logo,
		select: () => emit("guide", id),
	}))
	if (!props.agents.length) return guides
	return [
		{ key: "connected", label: __("Connected") },
		...props.agents.map(({ name, logo }) => ({
			key: `agent:${name}`,
			label: name,
			logo,
			connected: true,
			select: () => emit("connected", name),
		})),
		{ key: "guides", label: __("Connect another") },
		...guides,
	]
})
const selected = computed(() =>
	props.connectedName ? `agent:${props.connectedName}` : `guide:${props.guideId}`,
)

const list = useTemplateRef("list")
// A disconnected agent's row is still there, and still marked as selected, while it fades out.
const selectedRow = () =>
	list.value?.querySelector<HTMLElement>(":not(.row-leave-active) > [aria-current=true]")

defineExpose({ focusSelected: () => selectedRow()?.focus() })
</script>

<template>
	<!-- Not a flex column: a row leaving one would jump to its top. -->
	<div ref="list" class="relative space-y-0.5">
		<TransitionGroup name="row">
			<template v-for="row in rows" :key="row.key">
				<SidebarItem
					v-if="row.select"
					class="w-full shrink-0"
					:label="row.label"
					:active="row.key === selected"
					:aria-current="row.key === selected"
					:aria-label="row.connected ? __('{0}, connected', [row.label]) : undefined"
					:on-click="row.select"
				>
					<template #prefix><AgentLogo :logo="row.logo ?? null" class="size-4" /></template>
					<template v-if="row.connected" #suffix>
						<span class="lucide-check mr-2 size-4 text-ink-green-8" aria-hidden="true" />
					</template>
				</SidebarItem>
				<h3 v-else class="px-2 pb-1.5 pt-3 text-sm text-ink-gray-5 first:pt-0">
					{{ row.label }}
				</h3>
			</template>
		</TransitionGroup>
	</div>
</template>

<style scoped>
/* A row that moves for a new or gone agent. */
.row-move {
	transition: transform 200ms cubic-bezier(0.77, 0, 0.175, 1);
}
.row-enter-active {
	transition: opacity 200ms cubic-bezier(0.23, 1, 0.32, 1);
}
.row-leave-active {
	position: absolute;
	pointer-events: none;
	transition: opacity 120ms cubic-bezier(0.23, 1, 0.32, 1);
}
.row-enter-from,
.row-leave-to {
	opacity: 0;
}
@media (prefers-reduced-motion: reduce) {
	.row-move {
		transition: none;
	}
}
</style>
