<script setup lang="ts">
import { dayjs } from "frappe-ui"
import { computed } from "vue"

// A small calendar page: the day over the month.
const props = defineProps<{ date: string }>()
const day = computed(() => dayjs(props.date))
</script>

<template>
	<span
		class="grid size-10 shrink-0 content-center rounded-4 bg-surface-gray-2 text-center"
		:aria-label="day.format('D MMM YYYY')"
		role="img"
	>
		<span class="text-base font-semibold leading-4 tabular-nums text-ink-gray-8">
			{{ day.format("D") }}
		</span>
		<span class="text-xs leading-3 text-ink-gray-5">{{ day.format("MMM") }}</span>
	</span>
</template>
