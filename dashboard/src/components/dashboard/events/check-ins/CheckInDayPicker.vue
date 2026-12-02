<script setup lang="ts">
import { Button, Dropdown, dayjs } from "frappe-ui"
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

// "21–23 Nov", or "30 Nov – 2 Dec" across months.
const eventRange = computed(() => {
	const [first, last] = [props.eventDays[0], props.eventDays.at(-1)].map((date) => dayjs(date))
	if (!props.eventDays.length) return ""
	if (first.isSame(last, "day")) return first.format("D MMM")
	return first.isSame(last, "month")
		? `${first.format("D")}–${last.format("D MMM")}`
		: `${first.format("D MMM")} – ${last.format("D MMM")}`
})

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
		<Button
			variant="outline"
			icon-left="lucide-calendar"
			icon-right="lucide-chevron-down"
			:aria-label="__('Day')"
		>
			<span class="font-medium">{{ day ? dayName(day) : __("All days") }}</span>
			<span class="ms-1.5 text-ink-gray-5">{{ day ? caption(day) : eventRange }}</span>
		</Button>
	</Dropdown>
</template>
