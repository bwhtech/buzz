<script setup lang="ts">
import { Primitive } from "reka-ui"

// One fact of the event as a row you click to change. Empty, it says what to add and what
// guests see until then. Readonly, it is plain text.
defineProps<{
	title: string
	hint: string
	icon: string
	changeLabel: string
	empty?: boolean
	readonly?: boolean
}>()
</script>

<template>
	<!-- Primitive, not <component is>: "button" there resolves to frappe-ui's global Button. -->
	<Primitive
		:as="readonly ? 'div' : 'button'"
		:type="readonly ? undefined : 'button'"
		class="fact -mx-1.5 -my-1 flex items-center gap-3 rounded-4 px-1.5 py-1 text-left"
		:data-editable="!readonly || undefined"
	>
		<slot v-if="!empty" name="tile">
			<span class="fact-tile border-outline-gray-2 text-ink-gray-6" aria-hidden="true">
				<span class="size-4" :class="icon" />
			</span>
		</slot>
		<span
			v-else
			class="fact-tile fact-add border-dashed border-outline-gray-3 text-ink-gray-5"
			aria-hidden="true"
		>
			<span class="size-4" :class="icon" />
		</span>
		<span class="min-w-0 flex-1 leading-tight">
			<span v-if="!empty && !readonly" class="sr-only">{{ changeLabel }}: </span>
			<span class="block truncate text-base font-medium text-ink-gray-8">{{ title }}</span>
			<span class="block truncate text-p-sm text-ink-gray-5">{{ hint }}</span>
		</span>
		<span
			v-if="!empty && !readonly"
			class="fact-pencil lucide-pencil size-3.5 shrink-0 text-ink-gray-5"
			aria-hidden="true"
		/>
	</Primitive>
</template>

<style scoped>
.fact-tile {
	display: grid;
	place-items: center;
	flex-shrink: 0;
	width: 40px;
	height: 40px;
	border-width: 1px;
	border-radius: var(--radius-4);
}
.fact[data-editable] {
	transition: background-color 150ms ease;
}
.fact-add {
	transition:
		color 150ms ease,
		border-color 150ms ease;
}
.fact-pencil {
	opacity: 0;
	transition: opacity 150ms ease;
}
.fact[aria-expanded="true"] {
	background: var(--surface-gray-2);
}
.fact:focus-visible {
	outline: 2px solid var(--outline-gray-4);
}
.fact:focus-visible .fact-pencil,
.fact[aria-expanded="true"] .fact-pencil {
	opacity: 1;
}
@media (hover: none) {
	.fact-pencil {
		opacity: 1;
	}
}
@media (hover: hover) and (pointer: fine) {
	.fact[data-editable]:hover:not([aria-expanded="true"]) {
		background: var(--surface-gray-1);
	}
	.fact:hover .fact-pencil {
		opacity: 1;
	}
	.fact[data-editable]:hover .fact-add {
		color: var(--ink-gray-8);
		border-color: var(--outline-gray-4);
	}
}
</style>
