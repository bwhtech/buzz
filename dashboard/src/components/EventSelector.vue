<template>
	<div class="mb-6 size-full">
		<!-- Header - only show when there are events -->
		<h2 v-if="rows.length > 0" class="text-lg-semibold mb-4 text-gray-900 dark:text-white">
			{{ __("Select Event") }}
		</h2>

		<!-- Loading State -->
		<div
			v-if="eventsResource.loading && rows.length === 0"
			class="min-h-[50vh] flex justify-center items-center"
		>
			<div class="flex flex-col items-center gap-2">
				<Spinner class="w-6 h-6" />
				<div class="flex flex-col items-center">
					<p class="text-gray-600 dark:text-gray-400">{{ __("Loading events...") }}</p>
					<p class="text-gray-600 dark:text-gray-400">
						{{ __("Please wait while we load the events...") }}
					</p>
				</div>
			</div>
		</div>

		<!-- Events List View -->
		<ListView
			v-else
			:columns="columns"
			:rows="rows"
			row-key="name"
			:options="{
				selectable: false,
				showTooltip: true,
				onRowClick: handleEventSelect,
				emptyState: {
					title: __('No Events Available'),
					description: __(
						'There are currently no active events available for check-in. Events may be scheduled for later dates or may need to be published.',
					),
					button: {
						label: __('Refresh Events'),
						variant: 'solid',
						onClick: () => eventsResource.fetch(),
					},
				},
			}"
		/>
	</div>
</template>

<script setup lang="ts">
import { useOnline } from "@vueuse/core"
import { Spinner, dayjsLocal, useCall } from "frappe-ui"
import { ListView } from "frappe-ui/experimental"
import { computed, onMounted, ref, watch } from "vue"

import { type OfflineSavedEvent, savedOfflineEvents } from "@/composables/useOfflineCheckIn"
import type { BuzzEvent } from "@/types"

const emit = defineEmits(["select"])

const columns = [
	{ label: __("Event"), key: "title", width: 1.5 },
	{ label: __("Starts At"), key: "starts_at" },
	{ label: __("Ends At"), key: "ends_at" },
]

const formatTimestamp = (date?: string | null, time?: string | null) => {
	let formattedDate = ""
	let formattedTime = ""

	if (date || time) {
		const dateTimeStr = date ? `${date}${time ? "T" + time : "T00:00:00"}` : undefined

		const parsed = dayjsLocal(dateTimeStr)

		if (parsed.isValid()) {
			formattedDate = parsed.format("MMM DD, YYYY")
			formattedTime = parsed.format("h:mm A")
		}
	}

	if (!formattedDate && !formattedTime) return __("Date to be announced")
	if (formattedDate && !formattedTime) return formattedDate
	if (!formattedDate && formattedTime) return formattedTime
	return `${formattedDate} ${formattedTime}`
}

// Only the events whose team the user works the front desk for.
const eventsResource = useCall<BuzzEvent[]>({
	url: "/api/v2/method/buzz.api.checkin.get_checkin_events",
	transform(data) {
		return data.map((event) => ({
			...event,
			starts_at: formatTimestamp(event.start_date, event.start_time),
			ends_at: formatTimestamp(event.end_date, event.end_time),
		}))
	},
})

const online = useOnline()
const offlineEvents = ref<OfflineSavedEvent[]>([])
onMounted(() => {
	savedOfflineEvents().then((items) => {
		offlineEvents.value = items
	})
})
watch(online, (now) => {
	if (now) eventsResource.fetch()
})

const fallbackRows = computed(() =>
	offlineEvents.value.map((event) => ({
		name: event.name,
		title: event.title,
		starts_at: formatTimestamp(event.start_date, event.start_time),
		ends_at: formatTimestamp(event.end_date, null),
	})),
)

const rows = computed(() => {
	if (eventsResource.data) return eventsResource.data
	if (!online.value || eventsResource.error) return fallbackRows.value
	return []
})

const handleEventSelect = (event: { name: string | number }) => {
	emit("select", event)
}
</script>
