<script setup lang="ts">
import { Skeleton, dayjs } from "frappe-ui"
import { LineChart, NumberCard } from "frappe-ui/charts"
import { computed } from "vue"

import type { CheckInSummary } from "@/types"

// Guests who came on the day picked, or over the event; today's arrivals every 15 minutes while it runs.
const props = defineProps<{ summary: CheckInSummary | null; loading: boolean; day: string }>()

const checkedIn = computed(() => {
	if (!props.summary) return null
	if (!props.day) return props.summary.checked_in
	return props.summary.days.find((row) => row.date === props.day)?.count ?? 0
})
const percent = computed(() => {
	const total = props.summary?.total ?? 0
	return total ? Math.round(((checkedIn.value ?? 0) / total) * 100) : 0
})
const arrivals = computed(() => {
	const showsToday = !props.day || dayjs(props.day).isToday()
	return showsToday ? (props.summary?.arrivals ?? []) : []
})
</script>

<template>
	<!-- The card's own loading state is taller than the loaded card. -->
	<Skeleton v-if="loading" class="h-[88.5px] w-full rounded-5 sm:max-w-xs" />
	<NumberCard
		v-else
		class="!rounded-5 !border-outline-gray-2 !bg-surface-base sm:max-w-xs"
		:title="__('Checked in')"
		:value="checkedIn"
		:target="summary?.total ?? 0"
		:progress="{ value: percent }"
	/>

	<div v-if="arrivals.length" class="rounded-5 border border-outline-gray-2 bg-surface-base p-4">
		<div class="h-56">
			<LineChart
				:title="__('Arrivals today, every 15 minutes')"
				:data="arrivals"
				x="time"
				y="count"
				:y-axis="{ integer: true }"
				:series-config="{ count: { label: __('Arrivals'), echartOptions: { smooth: 0.3 } } }"
			/>
		</div>
	</div>
</template>
