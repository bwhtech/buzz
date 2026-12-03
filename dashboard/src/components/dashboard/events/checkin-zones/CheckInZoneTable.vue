<script setup lang="ts">
import { useMediaQuery } from "@vueuse/core"
import { Badge, Skeleton, dayjs } from "frappe-ui"
import { computed, ref } from "vue"

import type { TableColumn } from "@/components/common/dataTable"
import DataTable from "@/components/common/DataTable.vue"
import SectionHeader from "@/components/common/SectionHeader.vue"
import { tagColorClasses } from "@/components/common/tags/tagColors"
import type { TagColor, ZoneSummary } from "@/types"

import CheckInZoneDrawer from "./CheckInZoneDrawer.vue"
import {
	type CheckInZone,
	useCheckInZones,
	useEventTicketTypes,
	zoneTicketsLabel,
} from "./checkInZones"

// `readOnly` hides editing, for a member who cannot edit the event. `eventDays` scroll
// between the pinned columns, one count per day; the `day` picked pins beside the total.
const props = defineProps<{
	event: string
	stats: ZoneSummary[]
	eventDays: string[]
	day?: string
	readOnly?: boolean
	loading?: boolean
}>()
const emit = defineEmits<{ changed: [] }>()

const zones = useCheckInZones(props.event)
const ticketTypes = useEventTicketTypes(props.event)

type ZoneRow = {
	name: string
	title: string
	color: TagColor
	isDefault: boolean
	enabled: boolean
	zone: CheckInZone | null
	tickets: string
	checkedIn: number
	eligible: number
	dayCounts: Map<string, number>
}

function zoneRow(
	stat: Partial<ZoneSummary> & { name: string; title: string },
	zone: CheckInZone | null,
): ZoneRow {
	return {
		name: stat.name,
		title: stat.title,
		color: zone?.color ?? stat.color ?? "gray",
		isDefault: Boolean(stat.is_default),
		enabled: zone ? Boolean(zone.enabled) : true,
		zone,
		tickets: zone ? zoneTicketsLabel(zone, ticketTypes.data ?? []) : "",
		checkedIn: stat.checked_in ?? 0,
		eligible: stat.eligible ?? 0,
		dayCounts: new Map(stat.days?.map((day) => [day.date, day.count])),
	}
}

// Stats cover enabled zones only; disabled ones follow, so they can be turned back on.
const rows = computed(() => {
	const enabled = props.stats.map((stat) =>
		zoneRow(stat, zones.data?.find((row) => row.name === stat.name) ?? null),
	)
	const disabled = (zones.data ?? [])
		.filter((zone) => !zone.enabled)
		.map((zone) => zoneRow({ name: zone.name, title: zone.title }, zone))
	return [...enabled, ...disabled]
})

// On a phone the zone and its total stay pinned in slimmer columns, and the ticket
// list gives way to them.
const isPhone = useMediaQuery("(max-width: 639px)")
// A one-day event has nothing to break down: its total is its only day.
const dayColumns = computed<TableColumn[]>(() =>
	props.eventDays.length > 1
		? props.eventDays.map((day) => ({
				key: day,
				label: dayjs(day).format("ddd D"),
				width: 56,
				align: "right",
				...(day === props.day && {
					pin: "right",
					class: "!bg-surface-gray-1 font-medium !text-ink-gray-9",
				}),
			}))
		: [],
)
const columns = computed<TableColumn[]>(() =>
	isPhone.value
		? [
				{ key: "zone", label: __("Zone"), width: 128, pin: "left" },
				...dayColumns.value,
				{ key: "checkedIn", label: __("In"), width: 72, pin: "right", align: "right" },
			]
		: [
				{ key: "zone", label: __("Zone"), width: 220, pin: "left" },
				{ key: "tickets", label: __("Tickets"), width: 180, pin: "left" },
				...dayColumns.value,
				{ key: "checkedIn", label: __("Checked in"), width: 120, pin: "right", align: "right" },
			],
)

const count = (value: number) => value.toLocaleString()

const isDrawerOpen = ref(false)
const editing = ref<CheckInZone | null>(null)

function edit(zone: CheckInZone | null) {
	editing.value = zone
	isDrawerOpen.value = true
}
// Enabling or disabling a zone changes which ones have stats, as well as its own row.
function onSaved() {
	zones.reload()
	emit("changed")
}
</script>

<template>
	<section class="space-y-3">
		<div>
			<!-- Button height held: the Add action shows once write access is known. -->
			<SectionHeader
				class="min-h-7"
				:title="__('Check-in zones')"
				:action="
					readOnly
						? null
						: {
								label: __('Add'),
								iconLeft: 'lucide-plus',
								variant: 'subtle',
								onClick: () => edit(null),
							}
				"
			/>
			<p class="mt-1 text-p-base text-ink-gray-5">
				{{ __("Areas of the venue guests are checked in to, such as entry, workshops or lunch") }}
			</p>
		</div>

		<!-- One row, the default zone every event has. -->
		<Skeleton v-if="loading" class="h-[76.7px] w-full rounded-4 sm:h-[72px]" />
		<DataTable
			v-else
			:columns="columns"
			:rows="rows"
			:row-key="(row) => row.name"
			:clickable="!readOnly"
			@open="(row) => row.zone && edit(row.zone)"
		>
			<template #cell="{ row, column }">
				<span v-if="column.key === 'zone'" class="flex items-start gap-1.5 py-2">
					<span
						class="mt-1.5 size-2 shrink-0 rounded-full"
						:class="[tagColorClasses(row.color).dot, !row.enabled && 'opacity-50']"
						aria-hidden="true"
					/>
					<button
						v-if="row.zone && !readOnly"
						type="button"
						class="line-clamp-2 rounded-1 text-left font-medium [overflow-wrap:anywhere] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-outline-gray-4"
						:class="row.enabled ? 'text-ink-gray-9' : 'text-ink-gray-5'"
						dir="auto"
						:title="row.title"
						:aria-label="__('Edit zone {0}', [row.title])"
						@click.stop="edit(row.zone)"
					>
						{{ row.title }}
					</button>
					<span
						v-else
						class="line-clamp-2 font-medium [overflow-wrap:anywhere]"
						:class="row.enabled ? 'text-ink-gray-9' : 'text-ink-gray-5'"
						dir="auto"
						:title="row.title"
					>
						{{ row.title }}
					</span>
					<Badge
						v-if="row.isDefault && !isPhone"
						class="shrink-0"
						size="sm"
						:label="__('Default')"
					/>
					<Badge
						v-if="!row.enabled"
						class="shrink-0"
						size="sm"
						theme="amber"
						:label="__('Disabled')"
					/>
				</span>

				<span
					v-else-if="column.key === 'tickets'"
					class="block truncate"
					:class="row.enabled ? 'text-ink-gray-7' : 'text-ink-gray-5'"
					:title="row.tickets"
				>
					{{ row.tickets }}
				</span>

				<span
					v-else-if="
						row.dayCounts.has(column.key) || dayColumns.some((day) => day.key === column.key)
					"
					class="tabular-nums"
					:class="
						row.dayCounts.get(column.key) && (!day || day === column.key)
							? 'text-ink-gray-8'
							: 'text-ink-gray-4'
					"
				>
					{{ row.dayCounts.get(column.key) ? count(row.dayCounts.get(column.key)!) : "–" }}
				</span>
				<span v-else-if="!row.enabled" class="text-ink-gray-4">—</span>
				<span v-else-if="isPhone" class="flex flex-col py-1 leading-tight tabular-nums">
					<span class="text-ink-gray-9">{{ count(row.checkedIn) }}</span>
					<span class="text-xs text-ink-gray-5">{{ __("of {0}", [count(row.eligible)]) }}</span>
				</span>
				<span v-else class="whitespace-nowrap tabular-nums text-ink-gray-9">
					{{ count(row.checkedIn)
					}}<span class="text-ink-gray-5"> / {{ count(row.eligible) }}</span>
				</span>
			</template>
		</DataTable>
	</section>

	<CheckInZoneDrawer
		v-model:open="isDrawerOpen"
		:event="event"
		:zone="editing"
		:zones="zones"
		:ticket-types="ticketTypes.data ?? []"
		@saved="onSaved"
	/>
</template>
