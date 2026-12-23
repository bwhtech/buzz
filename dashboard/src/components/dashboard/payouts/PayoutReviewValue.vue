<script setup lang="ts">
import { computed, ref } from "vue"

const props = defineProps<{ value: string; masked?: boolean }>()
const shown = ref(false)
const text = computed(() => {
	if (!props.masked || shown.value) return props.value
	return "•".repeat(Math.max(0, props.value.length - 4)) + props.value.slice(-4)
})
</script>

<template>
	<button
		v-if="masked"
		type="button"
		class="group flex max-w-full items-center gap-2 rounded-2 tabular-nums focus-visible:outline-none focus-visible:focus-ring"
		:aria-label="shown ? __('Hide') : __('Show')"
		:aria-pressed="shown"
		@click="shown = !shown"
	>
		<span class="truncate">{{ text }}</span>
		<span
			:class="shown ? 'lucide-eye-off' : 'lucide-eye'"
			class="size-3.5 shrink-0 text-ink-gray-4 group-hover:text-ink-gray-7"
			aria-hidden="true"
		/>
	</button>
	<span v-else class="break-words">{{ text }}</span>
</template>
