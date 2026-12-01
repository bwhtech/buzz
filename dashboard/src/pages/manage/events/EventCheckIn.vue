<script setup lang="ts">
import { ErrorMessage, useCall } from "frappe-ui"
import { NumberCard } from "frappe-ui/charts"
import { computed, ref } from "vue"
import { useRoute, useRouter } from "vue-router"

import CheckInFeed from "@/components/dashboard/events/check-ins/CheckInFeed.vue"
import CheckInZoneTable from "@/components/dashboard/events/checkin-zones/CheckInZoneTable.vue"
import EventArchivedAlert from "@/components/dashboard/events/EventArchivedAlert.vue"
import EventPageHeader from "@/components/dashboard/events/EventPageHeader.vue"
import GuestInfoDrawer from "@/components/dashboard/events/GuestInfoDrawer.vue"
import QuickActionTile from "@/components/dashboard/events/QuickActionTile.vue"
import { useEventDays } from "@/composables/useEventDays"
import { useCanWriteEvent, useEventAccess } from "@/data/events"
import PageWithSidebar from "@/layouts/PageWithSidebar.vue"
import type { CheckInSummary, EventGuest, EventGuests, FrappeError } from "@/types"

const eventId = useRoute().params.eventId as string
const router = useRouter()

const summary = useCall<CheckInSummary, { event: string }>({
	url: "/api/v2/method/buzz.api.events.get_event_check_in_summary",
	params: { event: eventId },
})
const { days: eventDays } = useEventDays(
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

const message = (error: unknown) => (error as FrappeError | null)?.message
</script>

<template>
	<EventPageHeader :title="summary.data?.title" section="Check-in" />

	<PageWithSidebar>
		<EventArchivedAlert :event="eventId" />

		<NumberCard
			class="!rounded-5 !border-outline-gray-2 !bg-surface-base sm:max-w-xs"
			:title="__('Checked in')"
			:value="summary.data?.checked_in ?? null"
			:target="summary.data?.total ?? 0"
			:loading="summary.loading && !summary.data"
		/>
		<ErrorMessage :message="message(summary.error)" />

		<CheckInZoneTable
			:event="eventId"
			:stats="summary.data?.zones ?? []"
			:event-days="eventDays"
			:read-only="!canWrite.data?.has_permission"
			@changed="onZonesChanged"
		/>

		<CheckInFeed
			ref="feed"
			:event="eventId"
			:title="summary.data?.title"
			:start-date="summary.data?.start_date"
			:end-date="summary.data?.end_date"
			@open="openGuest"
		/>

		<template v-if="access.data?.guests === 'Edit'" #sidebar>
			<h3 class="text-p-sm font-medium text-ink-gray-5">{{ __("Quick actions") }}</h3>
			<QuickActionTile
				icon="lucide-scan-line"
				:title="__('Check in guests')"
				:subtitle="__('Scan tickets or search by name')"
				tone="green"
				@click="router.push({ name: 'check-in', params: { eventName: eventId } })"
			/>
		</template>
	</PageWithSidebar>

	<GuestInfoDrawer
		v-model:open="drawerOpen"
		:guest="guest"
		:has-previous="false"
		:has-next="false"
		@changed="onGuestChanged"
	/>
</template>
