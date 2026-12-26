<script setup lang="ts">
import { computed, onMounted, ref, useTemplateRef, watch } from "vue"

import type { ConnectedAgent } from "@/data/agents"

import { agentOptions, type AgentId } from "./agentGuides"
import AgentLogo from "./AgentLogo.vue"
import { logoForName, type AgentLogoId } from "./agentLogos"

const props = defineProps<{
	agents: ConnectedAgent[]
	connectedName: string | null
	guideId: AgentId
}>()
const emit = defineEmits<{ connected: [name: string]; guide: [id: AgentId] }>()

interface Row {
	key: string
	label: string
	// A row without one is a heading.
	logo?: AgentLogoId
	connected?: boolean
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
		...props.agents.map(({ name }) => ({
			key: `agent:${name}`,
			label: name,
			logo: logoForName(name),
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
	list.value?.querySelector<HTMLElement>("[aria-current=true]:not(.row-leave-active)")

// Null until measured, so the highlight starts on its row and does not slide there on opening.
const highlightTop = ref<number | null>(null)
const placeHighlight = () => (highlightTop.value = selectedRow()?.offsetTop ?? null)
onMounted(placeHighlight)
watch([selected, rows], placeHighlight, { flush: "post" })

defineExpose({ focusSelected: () => selectedRow()?.focus() })
</script>

<template>
	<div ref="list" class="relative">
		<span
			v-if="highlightTop !== null"
			class="highlight absolute inset-x-0 top-0 h-10 rounded-5 bg-surface-elevation-1 shadow-sm ring-1 ring-outline-gray-1 dark:bg-surface-gray-3"
			:style="{ transform: `translateY(${highlightTop}px)` }"
			aria-hidden="true"
		/>
		<TransitionGroup name="row">
			<template v-for="row in rows" :key="row.key">
				<button
					v-if="row.logo"
					class="relative flex h-10 w-full items-center gap-3 rounded-5 px-3 text-left text-base text-ink-gray-8 focus-visible:outline-none focus-visible:focus-ring"
					:aria-current="row.key === selected"
					@click="row.select"
				>
					<AgentLogo :logo="row.logo" class="size-5" />
					<span class="min-w-0 flex-1 truncate">{{ row.label }}</span>
					<span
						v-if="row.connected"
						class="lucide-check size-4 shrink-0 text-ink-green-8"
						role="img"
						:aria-label="__('Connected')"
					/>
				</button>
				<h3 v-else class="px-3 pb-1.5 pt-3 text-sm text-ink-gray-6 first-of-type:pt-0">
					{{ row.label }}
				</h3>
			</template>
		</TransitionGroup>
	</div>
</template>

<style scoped>
.highlight {
	transition: transform 160ms cubic-bezier(0.23, 1, 0.32, 1);
}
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
	.highlight,
	.row-move {
		transition: none;
	}
}
</style>
