<script setup lang="ts">
import { Button, Dropdown, call, dayjs, dayjsLocal, toast } from "frappe-ui"
import { computed, ref } from "vue"

import type { EventCheckIn, EventCheckIns } from "@/types"
import { downloadCsv } from "@/utils/csv"

type CheckInQuery = { filters: string; date: string; search: string }

// The scans on screen, all of them, one event day's, or the guests who came at all.
const props = defineProps<{
	event: string
	title?: string | null
	// What the list is showing, so "Shown" is the same list.
	query: CheckInQuery
	isFiltered: boolean
	eventDays: string[]
	dayName: (date: string) => string
}>()

const EVERY_CHECK_IN: CheckInQuery = { filters: "[]", date: "", search: "" }
const exporting = ref(false)

async function fetchAll(query: CheckInQuery): Promise<EventCheckIn[]> {
	const all: EventCheckIn[] = []
	for (let start = 0; ; start += 100) {
		const page: EventCheckIns = await call("buzz.api.events.get_event_check_ins", {
			event: props.event,
			...query,
			start,
			limit: 100,
		})
		all.push(...page.check_ins)
		if (!page.has_next_page) return all
	}
}

const timeOf = (row: EventCheckIn) => dayjsLocal(row.checked_in_at).format("YYYY-MM-DD HH:mm")

const checkInRows = (rows: EventCheckIn[]) => [
	["Ticket", "Name", "Email", "Ticket type", "Zone", "Day", "Checked in at", "Checked in by"],
	...rows.map((row) => [
		row.ticket,
		row.attendee_name ?? "",
		row.attendee_email ?? "",
		row.ticket_type ?? "",
		row.zone_title ?? "",
		row.date,
		timeOf(row),
		row.checked_in_by ?? "",
	]),
]

// Attended is a scan on one of the event's own days, at any zone: one row per guest, at
// their first scan.
function attendeeRows(rows: EventCheckIn[]) {
	const onEventDays = props.eventDays.length
		? rows.filter((row) => props.eventDays.includes(row.date))
		: rows
	const first = new Map<string, EventCheckIn>()
	for (const row of onEventDays.toReversed()) if (!first.has(row.ticket)) first.set(row.ticket, row)
	return [
		["Ticket", "Name", "Email", "Ticket type", "First check-in", "Zone"],
		...[...first.values()].map((row) => [
			row.ticket,
			row.attendee_name ?? "",
			row.attendee_email ?? "",
			row.ticket_type ?? "",
			timeOf(row),
			row.zone_title ?? "",
		]),
	]
}

async function download(name: string, query: CheckInQuery, toCsv = checkInRows) {
	exporting.value = true
	try {
		downloadCsv(`${props.title || "Event"} ${name}.csv`, toCsv(await fetchAll(query)))
	} catch {
		toast.error(__("Could not export the check-ins. Try again."))
	} finally {
		exporting.value = false
	}
}

const options = computed(() => [
	{
		group: __("Check-ins"),
		options: [
			{
				label: __("Shown"),
				icon: "lucide-download",
				onClick: () => download("check-ins", props.query),
			},
			...(props.isFiltered
				? [
						{
							label: __("All check-ins"),
							icon: "lucide-download",
							onClick: () => download("check-ins", EVERY_CHECK_IN),
						},
					]
				: []),
		],
	},
	...(props.eventDays.length > 1
		? [
				{
					group: __("One day"),
					options: props.eventDays.map((date) => ({
						label: `${props.dayName(date)} · ${dayjs(date).format("ddd D MMM")}`,
						icon: "lucide-calendar",
						onClick: () => download(`check-ins ${date}`, { ...EVERY_CHECK_IN, date }),
					})),
				},
			]
		: []),
	{
		group: __("Guests"),
		options: [
			{
				label: __("Attended"),
				icon: "lucide-user-check",
				onClick: () => download("attended", EVERY_CHECK_IN, attendeeRows),
			},
		],
	},
])
</script>

<template>
	<Dropdown :options="options" align="end">
		<Button :label="__('Export')" :loading="exporting">
			<template #prefix>
				<span class="lucide-download size-4" aria-hidden="true" />
			</template>
		</Button>
	</Dropdown>
</template>
