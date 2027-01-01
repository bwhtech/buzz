<script setup lang="ts">
import { onBeforeUnmount, ref, useId, watch } from "vue"

// Fills while it is held, and acts only when full. Works with a pointer, Space or Enter.
const HOLD_MS = 1500
const props = defineProps<{ label: string; disabled: boolean; busy?: boolean }>()
const emit = defineEmits<{ confirm: [] }>()
const isHolding = ref(false)
const hintId = useId()
let timer = 0

function start() {
	if (isHolding.value || props.disabled || props.busy) return
	isHolding.value = true
	timer = window.setTimeout(() => {
		isHolding.value = false
		emit("confirm")
	}, HOLD_MS)
}
// A key still down after the hold finishes repeats, which must not start another.
function startByKey(event: KeyboardEvent) {
	if (!event.repeat) start()
}
function stop() {
	window.clearTimeout(timer)
	isHolding.value = false
}
// Screen readers often send a click alone, with nothing to hold. A tap or a hold counts its clicks.
function confirmByClick(event: MouseEvent) {
	if (event.detail === 0 && !props.disabled && !props.busy) emit("confirm")
}
watch(() => props.disabled, stop)
onBeforeUnmount(stop)
</script>

<template>
	<button
		type="button"
		:disabled="disabled"
		:aria-disabled="busy || undefined"
		:aria-busy="busy || undefined"
		:aria-describedby="hintId"
		class="hold relative h-10 w-full select-none overflow-hidden rounded-5 bg-surface-red-2 text-lg-medium text-ink-red-7 focus-visible:focus-ring-red disabled:cursor-not-allowed disabled:opacity-50"
		:data-holding="isHolding || undefined"
		:style="{ '--hold': `${HOLD_MS}ms` }"
		@pointerdown.left="start"
		@pointerup="stop"
		@pointerleave="stop"
		@pointercancel="stop"
		@keydown.enter.prevent="startByKey"
		@keydown.space.prevent="startByKey"
		@keyup.prevent="stop"
		@click="confirmByClick"
		@blur="stop"
		@contextmenu.prevent
	>
		{{ label }}
		<span
			class="fill absolute inset-0 grid place-items-center bg-surface-red-7 text-ink-base dark:text-ink-red-9"
			aria-hidden="true"
		>
			{{ label }}
		</span>
	</button>
	<span :id="hintId" class="sr-only">{{ __("Press and hold to confirm.") }}</span>
</template>

<style scoped>
.hold {
	transition: transform 160ms cubic-bezier(0.23, 1, 0.32, 1);
}
.fill {
	clip-path: inset(0 100% 0 0);
	transition: clip-path 200ms cubic-bezier(0.23, 1, 0.32, 1);
}
.hold[data-holding] .fill {
	clip-path: inset(0);
	transition: clip-path var(--hold) linear;
}
@media (prefers-reduced-motion: no-preference) {
	.hold[data-holding] {
		transform: scale(0.98);
	}
}
</style>
