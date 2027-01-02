<script setup lang="ts">
import { Primitive } from "reka-ui"
import { RouterLink } from "vue-router"

import { useCopyToClipboard } from "@/composables/useCopyToClipboard"
import { eventUrl } from "@/utils/eventUrl"

import type { NextStep } from "./nextSteps"

// Where to go next, as equal tiles: most open a page, two act right here.
const props = defineProps<{ steps: NextStep[]; eventId: string; eventRoute: string }>()
const emit = defineEmits<{ pickLocation: [] }>()

const SHOWN = 6
const copy = useCopyToClipboard()

const tileProps = ({ page }: NextStep) =>
	page
		? { to: { name: page, params: page === "create-event" ? {} : { eventId: props.eventId } } }
		: { type: "button" }

function run({ key }: NextStep) {
	if (key === "location") emit("pickLocation")
	if (key === "share") copy(eventUrl(props.eventRoute), "Event link copied")
}
</script>

<template>
	<section class="space-y-3">
		<h2 class="flex h-7 items-center text-lg font-semibold text-ink-gray-9">Quick actions</h2>
		<div class="tiles grid gap-3">
			<!-- Primitive, not <component is>: "button" there resolves to frappe-ui's global Button. -->
			<Primitive
				:as="step.page ? RouterLink : 'button'"
				v-for="step in steps.slice(0, SHOWN)"
				:key="step.key"
				v-bind="tileProps(step)"
				class="tile flex flex-col items-start gap-3 rounded-5 border border-outline-gray-2 bg-surface-elevation-1 p-4 text-left"
				@click="run(step)"
			>
				<span class="size-4 text-ink-gray-7" :class="step.icon" aria-hidden="true" />
				<span>
					<span class="block text-p-base font-medium text-ink-gray-9">{{ step.title }}</span>
					<span class="mt-0.5 block text-p-sm text-ink-gray-5">{{ step.hint }}</span>
				</span>
			</Primitive>
		</div>
	</section>
</template>

<style scoped>
.tiles {
	grid-template-columns: repeat(3, minmax(0, 1fr));
}
@container overview (max-width: 600px) {
	.tiles {
		grid-template-columns: repeat(2, minmax(0, 1fr));
	}
}
.tile {
	transition:
		background-color 150ms ease,
		border-color 150ms ease,
		transform 160ms var(--ease-out);
}
.tile:active {
	transform: scale(0.98);
}
.tile:focus-visible {
	outline: 2px solid var(--outline-gray-4);
	outline-offset: 2px;
}
@media (hover: hover) and (pointer: fine) {
	.tile:hover {
		background: var(--surface-gray-1);
		border-color: var(--outline-gray-3);
	}
}
@media (prefers-reduced-motion: reduce) {
	.tile:active {
		transform: none;
	}
}
</style>
