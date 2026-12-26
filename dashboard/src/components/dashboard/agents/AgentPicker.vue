<script setup lang="ts">
import { agentOptions, type AgentId } from "./agentGuides"
import AgentLogo from "./AgentLogo.vue"

defineEmits<{ pick: [id: AgentId] }>()

const options = agentOptions()
</script>

<template>
	<div class="flex flex-col gap-4">
		<p class="text-p-base text-ink-gray-7">
			{{ __("Ask it about your events, guests and talks, and have it make changes for you.") }}
		</p>
		<div class="grid gap-2 sm:grid-cols-2">
			<button
				v-for="option in options"
				:key="option.id"
				class="tile flex h-14 items-center gap-3 rounded-5 px-3 text-left ring-1 ring-inset ring-outline-gray-2 focus-visible:outline-none focus-visible:focus-ring"
				@click="$emit('pick', option.id)"
			>
				<AgentLogo :logo="option.logo" class="size-5" />
				<span class="flex min-w-0 flex-col gap-0.5">
					<span class="truncate text-base font-medium text-ink-gray-9">{{ option.name }}</span>
					<span class="truncate text-sm text-ink-gray-6">{{ option.where }}</span>
				</span>
			</button>
		</div>
	</div>
</template>

<style scoped>
.tile {
	transition:
		transform 160ms cubic-bezier(0.23, 1, 0.32, 1),
		background-color 150ms ease;
}
.tile:active {
	transform: scale(0.98);
}
@media (hover: hover) and (pointer: fine) {
	.tile:hover {
		background-color: var(--surface-gray-2);
	}
}
@media (prefers-reduced-motion: reduce) {
	.tile:active {
		transform: none;
	}
}
</style>
