<script setup lang="ts">
import { useElementSize, useIntervalFn } from "@vueuse/core"
import { useRouteQuery } from "@vueuse/router"
import { ErrorMessage, useCall } from "frappe-ui"
import { computed, ref, useTemplateRef } from "vue"
import { useRoute, useRouter } from "vue-router"

import CheckInDayPicker from "@/components/dashboard/events/check-ins/CheckInDayPicker.vue"
import CheckInFeed from "@/components/dashboard/events/check-ins/CheckInFeed.vue"
import CheckInStats from "@/components/dashboard/events/check-ins/CheckInStats.vue"
import CheckInZoneTable from "@/components/dashboard/events/checkin-zones/CheckInZoneTable.vue"
import EventArchivedAlert from "@/components/dashboard/events/EventArchivedAlert.vue"
import EventPageHeader from "@/components/dashboard/events/EventPageHeader.vue"
import GuestInfoDrawer from "@/components/dashboard/events/GuestInfoDrawer.vue"
import QuickActionsSkeleton from "@/components/dashboard/events/QuickActionsSkeleton.vue"
import QuickActionTile from "@/components/dashboard/events/QuickActionTile.vue"
import { useEventDays } from "@/composables/useEventDays"
import { useCanWriteEvent, useEventAccess } from "@/data/events"
import PageWithSidebar from "@/layouts/PageWithSidebar.vue"
import type { CheckInSummary, EventGuest, EventGuests } from "@/types"
import { serverErrorMessage } from "@/utils/serverError"

const eventId = useRoute().params.eventId as string
const router = useRouter()

// The day scopes the count and the list, and lives in the URL; empty is the whole event.
// The zones keep every day and highlight this one.
const dayParam = useRouteQuery<string | null>("day", null)
const day = computed<string>({
	get: () => dayParam.value ?? "",
	set: (value) => (dayParam.value = value || null),
})

const summary = useCall<CheckInSummary, { event: string }>({
	url: "/api/v2/method/buzz.api.events.get_event_check_in_summary",
	params: { event: eventId },
})
// While the event is on, the numbers and the arrivals chart keep up with the door.
useIntervalFn(() => summary.data?.arrivals && summary.reload(), 30_000)
const { days: eventDays, dayName } = useEventDays(
	() => summary.data?.start_date,
	() => summary.data?.end_date,
)
const canWrite = useCanWriteEvent(eventId)
const access = useEventAccess(() => eventId)
access.fetch()

// A check-in row opens its guest, read through the guest list's own permission check.
const guest = ref<EventGuest | null>(null)
const guestLookup = useCall<EventGuests, { event: string; name: string; limit: number }>({
	url: "/api/v2/method/buzz.api.events.get_event_guests",
	immediate: false,
})
const openGuest = async (ticket: string) => {
	guest.value =
		(await guestLookup.submit({ event: eventId, name: ticket, limit: 1 }))?.guests[0] ?? null
}
const drawerOpen = computed<boolean>({
	get: () => guest.value !== null,
	set: (open) => !open && (guest.value = null),
})

const feed = ref<InstanceType<typeof CheckInFeed> | null>(null)

// A zone's name or colour shows on every one of its rows.
const onZonesChanged = () => {
	summary.reload()
	feed.value?.reload()
}

// A check-in made from the drawer changes the counts and adds a row to the feed.
const onGuestChanged = (ticket: string) => {
	summary.reload()
	feed.value?.reload()
	openGuest(ticket)
}

// One day with no stray scans has nothing to pick between, unless the URL picked one.
const showDayPicker = computed(
	() =>
		Boolean(day.value) ||
		eventDays.value.length > 1 ||
		(summary.data?.days ?? []).some((row) => !eventDays.value.includes(row.date)),
)

// The feed's day headers stick below the day bar.
const dayBar = useTemplateRef<HTMLElement>("dayBar")
const { height: dayBarHeight } = useElementSize(dayBar, undefined, { box: "border-box" })
</script>

<template>
	<EventPageHeader :title="summary.data?.title" section="Check-in" />

	<PageWithSidebar :style="{ '--day-bar-height': `${showDayPicker ? dayBarHeight : 0}px` }">
		<EventArchivedAlert :event="eventId" />

		<div
			v-if="showDayPicker"
			ref="dayBar"
			class="sticky top-0 z-10 -mx-4 bg-surface-elevation-1 px-4 py-2"
		>
			<CheckInDayPicker
				v-model="day"
				:event-days="eventDays"
				:counts="summary.data?.days ?? []"
				:day-name="dayName"
			/>
		</div>

		<CheckInStats :summary="summary.data" :loading="summary.loading && !summary.data" :day="day" />
		<ErrorMessage :message="serverErrorMessage(summary.error)" />

		<CheckInZoneTable
			:event="eventId"
			:stats="summary.data?.zones ?? []"
			:event-days="eventDays"
			:day="day"
			:read-only="!canWrite.data?.has_permission"
			:loading="summary.loading && !summary.data"
			@changed="onZonesChanged"
		/>

		<CheckInFeed
			ref="feed"
			:event="eventId"
			:date="day"
			:title="summary.data?.title"
			:start-date="summary.data?.start_date"
			:end-date="summary.data?.end_date"
			@open="openGuest"
		/>

		<!-- Kept while access loads, so the tile has a placeholder; dropped without access. -->
		<template v-if="access.data ? access.data.guests === 'Edit' : !access.error" #sidebar>
			<QuickActionsSkeleton v-if="!access.data" bare />
			<template v-else>
				<h3 class="text-p-sm font-medium text-ink-gray-5">{{ __("Quick actions") }}</h3>
				<QuickActionTile
					icon="lucide-scan-line"
					:title="__('Check in guests')"
					:subtitle="__('Scan tickets or search by name')"
					tone="green"
					@click="router.push({ name: 'check-in', params: { eventName: eventId } })"
				/>
			</template>
		</template>
	</PageWithSidebar>

	<GuestInfoDrawer
		v-model:open="drawerOpen"
		:guest="guest"
		:has-previous="false"
		:has-next="false"
		:team="guestLookup.data?.team ?? null"
		:tag-options="guestLookup.data?.tags ?? []"
		:can-tag="Boolean(guestLookup.data?.can_tag)"
		@changed="onGuestChanged"
	/>
</template>
