<script setup lang="ts">
// A numbered part of the dialog, joined to the next one by a line.
defineProps<{ number: number; title: string; last?: boolean }>()
</script>

<template>
	<section class="relative pl-9">
		<span
			v-if="!last"
			class="absolute -bottom-7 left-3 top-7 w-px bg-surface-gray-3"
			aria-hidden="true"
		/>
		<span
			class="absolute left-0 top-0 grid size-6 place-items-center rounded-full bg-surface-gray-3 text-sm font-medium tabular-nums text-ink-gray-8"
			aria-hidden="true"
		>
			{{ number }}
		</span>
		<h4 class="text-balance text-lg font-medium leading-6 text-ink-gray-9">{{ title }}</h4>
		<div class="mt-3"><slot /></div>
	</section>
</template>
