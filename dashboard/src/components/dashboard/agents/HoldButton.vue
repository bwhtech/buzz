<script setup lang="ts">
import { useTimeoutFn } from "@vueuse/core"
import { Button } from "frappe-ui"

/** A destructive button that acts once held for a second. Letting go early cancels. */
const props = defineProps<{ label: string; busy: boolean }>()
const emit = defineEmits<{ confirm: [] }>()

const HOLD_MS = 1000

const {
	isPending: holding,
	start,
	stop: release,
} = useTimeoutFn(() => emit("confirm"), HOLD_MS, { immediate: false })

function hold() {
	if (!props.busy) start()
}

function holdPointer(event: PointerEvent) {
	// Touch keeps sending to the button it started on, so sliding off would not cancel.
	;(event.target as Element).releasePointerCapture(event.pointerId)
	hold()
}

// Screen readers and voice control click without a press, so they have nothing to hold.
function clickWithoutPress(event: MouseEvent) {
	if (event.detail === 0 && !props.busy) emit("confirm")
}
</script>

<template>
	<Button
		class="hold relative select-none overflow-hidden"
		theme="red"
		:label="label"
		:data-holding="holding || busy ? '' : undefined"
		:aria-disabled="busy"
		@pointerdown.left="holdPointer"
		@pointerup="release"
		@pointerleave="release"
		@pointercancel="release"
		@contextmenu="release"
		@keydown.enter.space.prevent="!$event.repeat && hold()"
		@keyup.enter.space.prevent="release"
		@blur="release"
		@click="clickWithoutPress"
	>
		<template #suffix>
			<span
				class="fill absolute inset-0 grid place-items-center bg-surface-red-7 text-ink-base dark:text-ink-red-9"
				:style="{ '--hold': `${HOLD_MS}ms` }"
				aria-hidden="true"
			>
				{{ label }}
			</span>
		</template>
	</Button>
</template>

<style scoped>
.hold {
	transition:
		transform 160ms cubic-bezier(0.23, 1, 0.32, 1),
		background-color 150ms;
}
.hold[data-holding] {
	transform: scale(0.97);
}
/* Slow while deciding, quick to let go. */
.fill {
	clip-path: inset(0 100% 0 0);
	transition: clip-path 200ms cubic-bezier(0.23, 1, 0.32, 1);
}
.hold[data-holding] .fill {
	clip-path: inset(0);
	transition: clip-path var(--hold) linear;
}
/* The fill stays: it is what shows how long to hold. */
@media (prefers-reduced-motion: reduce) {
	.hold[data-holding] {
		transform: none;
	}
}
</style>
