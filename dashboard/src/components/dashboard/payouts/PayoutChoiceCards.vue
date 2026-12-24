<script setup lang="ts">
import { ErrorMessage } from "frappe-ui"
import { RadioGroupItem, RadioGroupRoot } from "reka-ui"

import type { PayoutChoice } from "@/utils/payoutChoices"

defineProps<{ label: string; choices: PayoutChoice[]; error?: string }>()
const emit = defineEmits<{ pick: [] }>()
const model = defineModel<string>({ required: true })

// Arrow keys select by clicking too, but with a count of 0, so only a pointer moves on.
// The second click of a double click can land on the next step's cards, so it is ignored.
function pick(event: CustomEvent<{ originalEvent: MouseEvent }>, value: string) {
	const clicks = event.detail.originalEvent.detail
	if (clicks > 1) event.preventDefault()
	if (clicks !== 1) return
	model.value = value
	emit("pick")
}
</script>

<template>
	<div class="space-y-1.5">
		<RadioGroupRoot
			:model-value="model || undefined"
			:aria-label="label"
			:aria-invalid="Boolean(error) || undefined"
			class="grid gap-2 sm:grid-cols-2"
			@update:model-value="model = String($event)"
		>
			<RadioGroupItem
				v-for="choice in choices"
				:key="choice.value"
				:value="choice.value"
				@select="pick($event, choice.value)"
				class="card flex w-full items-center gap-3 rounded-5 border border-outline-gray-2 p-2.5 text-left focus-visible:outline-none focus-visible:focus-ring"
				:style="{
					'--tile': `var(--surface-${choice.hue}-2)`,
					'--glyph': `var(--ink-${choice.hue}-7)`,
				}"
			>
				<span
					class="tile grid size-9 shrink-0 place-items-center rounded-4 bg-surface-gray-2 text-ink-gray-6"
				>
					<span :class="choice.icon" class="size-4" aria-hidden="true" />
				</span>
				<span class="min-w-0 flex-1">
					<span class="block truncate text-base font-medium text-ink-gray-8">
						{{ choice.label }}
					</span>
					<span class="mt-1 block truncate text-sm text-ink-gray-5">{{ choice.description }}</span>
				</span>
			</RadioGroupItem>
		</RadioGroupRoot>
		<ErrorMessage v-if="error" :message="error" />
	</div>
</template>

<style scoped>
.card {
	transition:
		border-color 150ms ease,
		box-shadow 150ms ease,
		transform 160ms cubic-bezier(0.23, 1, 0.32, 1);
}
.card:active {
	transform: scale(0.98);
}
.card[data-state="checked"] {
	border-color: var(--outline-gray-5);
	box-shadow: 0 0 0 1px var(--outline-gray-5);
}
.tile {
	transition:
		background-color 150ms ease,
		color 150ms ease;
}
.card[data-state="checked"] .tile {
	background-color: var(--tile);
	color: var(--glyph);
}
@media (hover: hover) and (pointer: fine) {
	.card:hover:not([data-state="checked"]) {
		border-color: var(--outline-gray-3);
	}
	.card:hover .tile {
		background-color: var(--tile);
		color: var(--glyph);
	}
}
@media (prefers-reduced-motion: reduce) {
	.card:active {
		transform: none;
	}
}
</style>
