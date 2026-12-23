<script setup lang="ts">
import { Button } from "frappe-ui"
import { nextTick, useTemplateRef, watch } from "vue"

const props = defineProps<{ open: boolean }>()
const emit = defineEmits<{ keep: []; discard: [] }>()

const card = useTemplateRef("card")
let before: Element | null = null

// The question takes the cursor, and gives it back to the field when they stay.
watch(
	() => props.open,
	async (open) => {
		if (open) before = document.activeElement
		await nextTick()
		if (open) card.value?.querySelector<HTMLElement>("[data-keep]")?.focus()
		else if (before instanceof HTMLElement && before.isConnected) before.focus()
	},
	// Before the update: the fields behind turn inert with it, which drops the cursor.
	{ flush: "sync" },
)
</script>

<template>
	<Transition name="ask">
		<div
			v-if="open"
			class="veil absolute inset-0 z-20 grid place-items-center rounded-7 p-6"
			@keydown.esc.stop="emit('keep')"
		>
			<div
				ref="card"
				role="alertdialog"
				aria-labelledby="payout-discard-title"
				aria-describedby="payout-discard-detail"
				class="ask-card w-full max-w-80 rounded-6 bg-surface-elevation-1 p-5 shadow-xl"
			>
				<h4 id="payout-discard-title" class="text-lg font-semibold text-ink-gray-9">
					{{ __("Discard your details?") }}
				</h4>
				<p id="payout-discard-detail" class="mt-1.5 text-p-base text-ink-gray-6">
					{{ __("We don’t save them, so you’ll have to enter them again.") }}
				</p>
				<div class="mt-5 grid grid-cols-2 gap-2">
					<Button type="button" theme="red" :label="__('Discard')" @click="emit('discard')" />
					<Button
						data-keep
						type="button"
						variant="solid"
						:label="__('Keep Editing')"
						@click="emit('keep')"
					/>
				</div>
			</div>
		</div>
	</Transition>
</template>

<style scoped>
/* Dims the form without hiding it: what would be lost stays in view. */
.veil {
	background-color: color-mix(in srgb, var(--surface-gray-1) 70%, transparent);
	backdrop-filter: blur(2px);
}
.ask-enter-active,
.ask-enter-active .ask-card {
	transition:
		opacity 200ms cubic-bezier(0.23, 1, 0.32, 1),
		transform 200ms cubic-bezier(0.23, 1, 0.32, 1);
}
.ask-leave-active,
.ask-leave-active .ask-card {
	transition:
		opacity 120ms ease-out,
		transform 120ms ease-out;
}
.ask-enter-from,
.ask-leave-to {
	opacity: 0;
}
.ask-enter-from .ask-card,
.ask-leave-to .ask-card {
	transform: scale(0.96);
}
@media (prefers-reduced-motion: reduce) {
	.ask-enter-from .ask-card,
	.ask-leave-to .ask-card {
		transform: none;
	}
}
</style>
