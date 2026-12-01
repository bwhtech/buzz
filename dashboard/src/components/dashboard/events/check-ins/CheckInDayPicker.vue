<script setup lang="ts">
import { Dropdown, dayjs } from "frappe-ui"
import { computed } from "vue"

import type { CheckInDay } from "@/types"

// One date button for the whole page: the event, each of its days, and any day outside
// it that had a scan. An empty model is the whole event.
const props = defineProps<{
	eventDays: string[]
	// Guests checked in on each day with a scan, outside the event too.
	counts: CheckInDay[]
	dayName: (date: string) => string
}>()
const day = defineModel<string>({ required: true })

const countOf = (date: string) => props.counts.find((row) => row.date === date)?.count ?? 0
const caption = (date: string) => dayjs(date).format("ddd D MMM")

// A day outside the event sits under its own heading, so its date says enough.
const name = (date: string) =>
	props.eventDays.includes(date) ? `${props.dayName(date)}, ${caption(date)}` : caption(date)

const option = (date: string) => ({
	label: `${name(date)} · ${countOf(date).toLocaleString()}`,
	icon: date === day.value ? "lucide-check" : "lucide-calendar",
	onClick: () => (day.value = date),
})

const groups = computed(() => {
	const outside = props.counts
		.map((row) => row.date)
		.filter((date) => !props.eventDays.includes(date))
	return [
		{
			group: __("Event"),
			options: [
				{
					label: __("All days"),
					icon: day.value ? "lucide-calendar-range" : "lucide-check",
					onClick: () => (day.value = ""),
				},
			],
		},
		...(props.eventDays.length
			? [{ group: __("Event days"), options: props.eventDays.map(option) }]
			: []),
		...(outside.length ? [{ group: __("Outside the event"), options: outside.map(option) }] : []),
	]
})
</script>

<template>
	<Dropdown :options="groups" align="start">
		<button
			type="button"
			class="inline-flex h-8 items-center gap-2 rounded-5 border border-outline-gray-2 bg-surface-base px-2.5 text-base text-ink-gray-8 transition-[border-color,transform] duration-150 ease-out focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-outline-gray-4 active:scale-[0.97] motion-reduce:transform-none [@media(hover:hover)]:hover:border-outline-gray-3"
			:aria-label="__('Day')"
		>
			<span class="lucide-calendar size-4 text-ink-gray-5" aria-hidden="true" />
			<span class="font-medium">{{ day ? dayName(day) : __("All days") }}</span>
			<span v-if="day" class="text-ink-gray-5">{{ caption(day) }}</span>
			<span class="lucide-chevron-down size-4 text-ink-gray-5" aria-hidden="true" />
		</button>
	</Dropdown>
</template>
