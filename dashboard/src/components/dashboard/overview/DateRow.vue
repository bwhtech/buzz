<script setup lang="ts">
import { Button, ErrorMessage, Popover, toast } from "frappe-ui"
import { computed, reactive, ref, watch } from "vue"

import DateBadge from "@/components/common/DateBadge.vue"
import ScheduleCalendar from "@/components/dashboard/events/create/schedule/ScheduleCalendar.vue"
import { today } from "@/components/dashboard/events/create/schedule/scheduleTime"
import TimeWheel from "@/components/dashboard/events/create/schedule/TimeWheel.vue"
import { useScheduleRange } from "@/components/dashboard/events/create/schedule/useScheduleRange"

import FactRow from "./FactRow.vue"
import type { EventSummary, SaveEvent } from "./overviewData"

// The date, changed in place with the calendar and time wheels of the create page.
// A second day clicked after the first makes it a multi-day event.
const props = defineProps<{
	summary: EventSummary
	save: SaveEvent
	canWrite: boolean
	hasTicketHolders: boolean
}>()

const open = ref(false)
const isSaving = ref(false)
const error = ref("")
const draft = reactive({ ...props.summary.schedule })
const month = ref(draft.startDate || today())
const range = useScheduleRange(draft)
const { phase, sameDay, shownEnd, hovered, endTime, finish } = range

// The range keeps an event's length as it moves, which needs a date to measure from.
const startTime = computed({
	get: () => draft.startTime,
	set: (time: string) => {
		if (draft.startDate) range.startTime.value = time
		else draft.startTime = time
	},
})
function pickDate(date: string) {
	if (!draft.startDate) draft.startDate = draft.endDate = date
	range.pickDate(date)
}

watch(open, (isOpen) => {
	if (!isOpen) return
	finish()
	error.value = ""
	Object.assign(draft, props.summary.schedule)
	month.value = draft.startDate || today()
})

async function submit(values: Record<string, string | null>) {
	isSaving.value = true
	error.value = await props.save(values)
	isSaving.value = false
	if (!error.value) open.value = false
	else if (!open.value) toast.error(error.value)
}

function saveDate() {
	finish()
	return submit({
		start_date: draft.startDate,
		start_time: draft.startTime,
		end_date: draft.endDate,
		end_time: draft.endTime,
		time_zone: draft.timeZone,
	})
}

// Dates that are already over reach nobody: the server only emails about what is ahead.
const emailsGuests = computed(() => props.hasTicketHolders && draft.endDate >= today())

const removeDate = () =>
	submit({ start_date: null, start_time: null, end_date: null, end_time: null })

const row = computed(() => {
	const { startDate, dateLabel, timeLabel } = props.summary
	if (startDate || !props.canWrite) return { title: dateLabel, hint: timeLabel, empty: !startDate }
	return { title: "Add date and time", hint: `Guests see “${dateLabel}”`, empty: true }
})
</script>

<template>
	<FactRow v-if="!canWrite" v-bind="row" readonly icon="lucide-calendar" change-label="Change date">
		<template #tile><DateBadge :date="summary.startDate" size="sm" /></template>
	</FactRow>
	<Popover v-else v-model:open="open" align="end" :offset="6">
		<template #trigger>
			<FactRow v-bind="row" icon="lucide-calendar-plus" change-label="Change date">
				<template #tile><DateBadge :date="summary.startDate" size="sm" /></template>
			</FactRow>
		</template>

		<div class="flex w-[min(680px,calc(100vw-2rem))] flex-col gap-4 p-4">
			<div class="grid grid-cols-2 gap-4 sm:grid-cols-[252px_minmax(0,1fr)_minmax(0,1fr)]">
				<ScheduleCalendar
					v-model:month="month"
					class="col-span-2 sm:col-span-1"
					:start="draft.startDate"
					:end="shownEnd"
					:min="phase === 'end' && draft.startDate ? draft.startDate : today()"
					@pick="pickDate"
					@hover="(date: string) => (hovered = date)"
				/>
				<TimeWheel
					v-model="startTime"
					label="Start time"
					class="sm:border-l sm:border-outline-gray-1 sm:pl-4"
				/>
				<TimeWheel
					v-model="endTime"
					label="End time"
					:after="sameDay ? draft.startTime : undefined"
				/>
			</div>
			<ErrorMessage v-if="error" :message="error" />
			<div class="flex flex-wrap items-center justify-end gap-2">
				<Button
					v-if="summary.startDate"
					variant="ghost"
					label="Remove date"
					:disabled="isSaving"
					@click="removeDate"
				/>
				<p v-if="emailsGuests" class="text-p-sm text-ink-gray-5">
					Saving emails everyone with a ticket.
				</p>
				<Button
					class="ml-auto"
					variant="solid"
					label="Save date"
					:loading="isSaving"
					:disabled="!draft.startDate"
					@click="saveDate"
				/>
			</div>
		</div>
	</Popover>
</template>
