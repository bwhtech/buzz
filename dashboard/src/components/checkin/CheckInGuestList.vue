<script setup lang="ts">
import "@public/themes/countdown.css"
import "@public/themes/event_card.css"
import { useIntersectionObserver } from "@vueuse/core"
import {
	Button,
	Dropdown,
	Icon,
	LoadingText,
	TextInput,
	dayjsLocal,
	toast,
	useCall,
} from "frappe-ui"
import { computed, onMounted, ref, watch } from "vue"
import { useRoute, useRouter } from "vue-router"

import CheckInGuestRow from "@/components/checkin/CheckInGuestRow.vue"
import CheckInZoneSelect from "@/components/checkin/CheckInZoneSelect.vue"
import GuestCheckInDialog from "@/components/checkin/GuestCheckInDialog.vue"
import EmptyState from "@/components/common/EmptyState.vue"
import QRScanner from "@/components/QRScanner.vue"
import { useCheckInApp } from "@/composables/useCheckInApp"
import { useCheckInZone } from "@/composables/useCheckInZone"
import { useEventGuests } from "@/composables/useEventGuests"
import { useIsMobile } from "@/composables/useIsMobile"
import type { ListOrder } from "@/composables/useListQuery"
import {
	type OfflineResult,
	checkInOffline,
	findGuest,
	isQueued,
	recordRosterZones,
	undoOffline,
	useOfflineCheckIn,
} from "@/composables/useOfflineCheckIn"
import {
	type ValidationResult,
	playSuccessBeep,
	useTicketValidation,
} from "@/composables/useTicketValidation"
import type { EventGuest, GuestZone, ZoneStatus } from "@/types"
import { formatPriceOrFree } from "@/utils/currency"
import { timeLabel12Hour } from "@/utils/dateLabels"
import { isLive, isNetworkError, zoneOf } from "@/utils/offlineCheckIn"
import { serverErrorMessage } from "@/utils/serverError"

// `scan` opens the camera straight away, for Scan tickets on the event list.
const props = defineProps<{ event: string; scan?: boolean }>()

const search = ref("")
// "1" and "0" narrow the list on the server; anything else is everyone.
const tab = ref("all")

// The zone drives the list itself, and the zones come back with the list.
const zones = ref<GuestZone[]>([])
const { selected: selectedZone, zone, defaultZone } = useCheckInZone(props.event, zones)

const { guests, loadMore, page, loadingFirstPage, loadingMore, searchPending } = useEventGuests(
	props.event,
	search,
	ref<ListOrder>("desc"),
	ref([]),
	{ url: "/api/v2/method/buzz.api.checkin.get_checkin_guests", checkedIn: tab, zone },
)

// The copy for offline use is refreshed once each time the page opens online.
let downloaded = false
const {
	online,
	offline,
	roster,
	rosterReady,
	download,
	syncing,
	pending,
	guests: offlineGuests,
	sync,
} = useOfflineCheckIn(props.event, {
	onSynced: () => {
		downloaded = false
		page.reload()
	},
	onReconnect: () => {
		if (page.error || !page.data) page.reload()
	},
})
const { warm } = useCheckInApp()
onMounted(() => warm())

// Use the device roster when offline, on a flaky connection, or while reconnecting to the server.
const usingRoster = computed(
	() =>
		!!roster.value && (offline.value || isNetworkError(page.error) || (!page.data && !page.error)),
)

// Offline, the event and its guests come from the copy saved on this device.
const info = computed(() => page.data ?? roster.value?.meta)
watch(
	() => info.value?.zones,
	(value) => value && (zones.value = value),
)
const offlineShown = ref(50)
watch([search, tab, zone], () => (offlineShown.value = 50))
const rows = computed(() =>
	usingRoster.value
		? offlineGuests({ search: search.value, checkedIn: tab.value, zone: zone.value }).slice(
				0,
				offlineShown.value,
			)
		: guests.value,
)
const offlineAll = computed(() =>
	usingRoster.value ? offlineGuests({ search: "", checkedIn: "all", zone: zone.value }) : [],
)

// Said only when it changes what the desk can trust; a healthy connection says nothing.
const connection = computed(() => {
	if (syncing.value) return "Syncing check-ins"
	if (offline.value || isNetworkError(page.error))
		return pending.value ? `Offline · ${pending.value} to send` : "Offline"
	return pending.value ? `${pending.value} check-ins to send` : ""
})

// Where the open guest stands at each zone; the row carries it, a check-in refreshes it.
const zoneStatuses = ref<ZoneStatus[]>([])

// Check-ins made here since the last fetch. A fetch carries the server's own count, which
// already includes them, so the tally starts over with every response.
const localCheckIns = ref(0)
// The search the shown rows belong to; offline, the list filters as you type.
const loadedSearch = ref("")
const shownSearch = computed(() => (usingRoster.value ? search.value.trim() : loadedSearch.value))
watch(
	() => page.data,
	(data) => {
		localCheckIns.value = 0
		loadedSearch.value = search.value.trim()
		if (data && !downloaded) {
			downloaded = true
			download(data)
		}
	},
)

const initialLoading = computed(
	() => !info.value && (!page.error || (!online.value && !rosterReady.value)),
)
const reloading = computed(
	() =>
		!usingRoster.value && !initialLoading.value && (searchPending.value || loadingFirstPage.value),
)

const emptyState = computed(() => {
	if (!total.value && !shownSearch.value)
		return {
			title: "No guests yet",
			description: "Guests show up here once tickets are booked.",
			icon: "lucide-users",
		}
	if (shownSearch.value)
		return {
			title: `No guests match “${shownSearch.value}”`,
			description:
				tab.value === "all"
					? "Check the spelling, or search by email or ticket ID."
					: "Check the spelling, or look under All.",
			icon: "lucide-search-x",
		}
	const titles: Record<string, string> = {
		"1": "Nobody has checked in yet",
		"0": "Everyone is in",
	}
	return { title: titles[tab.value] ?? "No guests yet", icon: "lucide-users" }
})

const total = computed(() =>
	usingRoster.value ? offlineAll.value.length : (page.data?.total ?? 0),
)
const checkedInCount = computed(() =>
	usingRoster.value
		? offlineAll.value.filter((guest) => guest.checked_in_at).length
		: (page.data?.checked_in ?? 0) + localCheckIns.value,
)

const tabs = computed(() => [
	{ label: "All", value: "all", count: total.value },
	{ label: "Checked in", value: "1", count: checkedInCount.value },
	{ label: "Not checked in", value: "0", count: total.value - checkedInCount.value },
])

const formatCount = (value: number) => new Intl.NumberFormat().format(value)

const tabLabel = computed(() => tabs.value.find((option) => option.value === tab.value)!.label)
const tabMenu = computed(() =>
	tabs.value.map((option) => ({
		label: `${option.label}  ·  ${formatCount(option.count)}`,
		icon: option.value === tab.value ? "lucide-check" : undefined,
		onClick: () => (tab.value = option.value),
	})),
)

// The saved roster's flag is from when it was saved, so offline the device's clock decides.
const isLiveNow = computed(() =>
	usingRoster.value && info.value ? isLive(info.value) : Boolean(info.value?.is_live),
)

// Live, the day is today: the line carries the hours instead.
const hours = computed(() => {
	const data = info.value
	if (!data?.start_time) return ""
	return [data.start_time, data.end_time]
		.filter((value): value is string => Boolean(value))
		.map(timeLabel12Hour)
		.join(" – ")
})

const startsAt = computed(() => {
	const data = info.value
	if (!data) return ""
	if (!data.start_date) return __("Date to be announced")
	const date = dayjsLocal(`${data.start_date}T${data.start_time || "00:00:00"}`)
	return date.format(data.start_time ? "ddd D MMM, h:mm A" : "ddd D MMM")
})

const selectedGuest = ref<EventGuest | null>(null)
const payment = ref<string | null>(null)
const guestOpen = ref(false)
// Owned separately from useCall.error because useCall.reset() leaves error intact.
const actionError = ref("")

const openGuest = (
	guest: EventGuest,
	paid: string | null = null,
	scannedStatuses?: ZoneStatus[],
) => {
	checkInCall.reset()
	undoCall.reset()
	actionError.value = ""
	selectedGuest.value = guest
	zoneStatuses.value = scannedStatuses ?? guest.zones
	payment.value = paid
	guestOpen.value = true
}

// Rows are patched in place rather than refetched, so the pages already scrolled through stay.
// Only a change in the zone the list shows touches its rows and tally.
const setCheckedIn = (ticket: string, at: string | null) => {
	if ((actionZone.value || defaultZone.value) !== (zone.value || defaultZone.value)) return
	for (const guest of [guests.value.find((row) => row.name === ticket), selectedGuest.value])
		if (guest?.name === ticket) guest.checked_in_at = at
	if (!usingRoster.value) localCheckIns.value += at ? 1 : -1
}

const updateZones = (ticket: string, statuses: ZoneStatus[]) => {
	zoneStatuses.value = statuses
	recordRosterZones(ticket, statuses)
	const row = guests.value.find((guest) => guest.name === ticket)
	if (row) row.zones = statuses
}

interface CheckInResponse {
	message: string
	ticket: { id: string; check_in_time: string }
	zones: ZoneStatus[]
}

// One check-in at a time: the row or dialog that started it shows the spinner.
const busyTicket = ref<string | null>(null)

const onCheckedIn = (data: CheckInResponse) => {
	busyTicket.value = null
	actionError.value = ""
	updateZones(data.ticket.id, data.zones)
	setCheckedIn(data.ticket.id, data.ticket.check_in_time)
	playSuccessBeep()
	toast.success(data.message)
	// Long enough to see the button turn into "Checked in", then out of the way.
	// In "Any zone" mode the dialog lists more zones to act on, so it stays.
	if (guestOpen.value && zone.value) setTimeout(() => (guestOpen.value = false), 600)
}

const settleOffline = (result: OfflineResult, done: (data: CheckInResponse) => void) => {
	busyTicket.value = null
	actionError.value = result.error ?? ""
	if (!result.error) done(result as CheckInResponse)
	else if (!guestOpen.value) toast.error(result.error)
}

const checkInCall = useCall<CheckInResponse, { ticket_id: string; zone?: string }>({
	url: "/api/v2/method/buzz.api.checkin.checkin_ticket",
	method: "POST",
	immediate: false,
	onSuccess: (data) => {
		onCheckedIn(data)
		// Back on a flaky connection: send what was queued while it was down, or recover the list.
		sync()
		if (page.error) page.reload()
	},
	onError: (error) => {
		// The browser thinks it is online but the request never landed: queue it instead.
		const ticket = busyTicket.value
		if (ticket && isNetworkError(error) && findGuest(ticket))
			return settleOffline(checkInOffline(ticket, actionZone.value), onCheckedIn)
		busyTicket.value = null
		const message = serverErrorMessage(error) || "Check-in failed"
		// An open dialog shows the error itself; a row has nowhere else to say it.
		if (guestOpen.value) actionError.value = message
		else toast.error(message)
	},
})

// A row in "Any zone" mode names its own zone; otherwise the selected zone applies.
const actionZone = ref("")

const zoneParams = (ticket: string, rowZone = "") => {
	actionZone.value = rowZone || zone.value
	return { ticket_id: ticket, ...(actionZone.value && { zone: actionZone.value }) }
}

const checkIn = (ticket: string, rowZone?: string) => {
	if (busyTicket.value) return
	actionError.value = ""
	const params = zoneParams(ticket, rowZone)
	if (offline.value) return settleOffline(checkInOffline(ticket, actionZone.value), onCheckedIn)
	busyTicket.value = ticket
	checkInCall.submit(params).catch(() => {})
}

// Undo lives only in the guest dialog, so its errors show there too.
const undoCall = useCall<CheckInResponse, { ticket_id: string; zone?: string }>({
	url: "/api/v2/method/buzz.api.checkin.undo_checkin",
	method: "POST",
	immediate: false,
	onSuccess: onUndone,
	onError: (error) => {
		busyTicket.value = null
		actionError.value = serverErrorMessage(error) || "Could not undo check-in"
	},
})

function onUndone(data: CheckInResponse) {
	busyTicket.value = null
	actionError.value = ""
	updateZones(data.ticket.id, data.zones)
	setCheckedIn(data.ticket.id, null)
	toast.success(data.message)
}

const undoCheckIn = (ticket: string, rowZone?: string) => {
	if (busyTicket.value) return
	actionError.value = ""
	const params = zoneParams(ticket, rowZone)
	if (offline.value || isQueued(ticket, actionZone.value))
		return settleOffline(undoOffline(ticket, actionZone.value), onUndone)
	busyTicket.value = ticket
	undoCall.submit(params).catch(() => {})
}

// Scan sits at the top; once a long list scrolls it away, it follows the thumb on a phone.
const scanButton = ref<HTMLElement | null>(null)
const scanInView = ref(true)
useIntersectionObserver(scanButton, ([entry]) => (scanInView.value = !!entry?.isIntersecting))

const sentinel = ref<HTMLElement | null>(null)
const more = () => (usingRoster.value ? (offlineShown.value += 50) : loadMore())
useIntersectionObserver(sentinel, ([entry]) => entry?.isIntersecting && more(), {
	rootMargin: "400px",
})

const scanning = ref(props.scan)
// Opened once from ?scan=1: a reload or Back shouldn't start the camera again.
const route = useRoute()
const router = useRouter()
onMounted(() => {
	if (!props.scan) return
	const { scan: _scan, ...query } = route.query
	router.replace({ query })
})
const isMobile = useIsMobile()
const { validationResult, scanZone } = useTicketValidation()
watch(zone, (value) => (scanZone.value = value), { immediate: true })

const guestFromScan = (result: ValidationResult): EventGuest => {
	const ticket = result.ticket!
	const base = (usingRoster.value
		? findGuest(ticket.id)
		: guests.value.find((guest) => guest.name === ticket.id)) ??
		findGuest(ticket.id) ?? {
			name: ticket.id,
			attendee_name: ticket.attendee_name,
			attendee_email: ticket.attendee_email,
			ticket_type: ticket.ticket_type,
			registered_at: null,
			add_ons: ticket.add_ons.map((addOn) => ({
				title: addOn.add_on_title || addOn.add_on,
				value: addOn.value ?? null,
			})),
			zones: [],
			booking: null,
			answers: [],
			tags: [],
		}
	const statuses = result.zones ?? base.zones
	return {
		...base,
		zones: statuses,
		checked_in_at: zoneOf({ ...base, zones: statuses }, zone.value)?.checked_in_at ?? null,
	}
}

watch(validationResult, (result) => {
	if (!result?.ticket) return
	const paid = result.payment_details
	openGuest(
		guestFromScan(result),
		paid ? formatPriceOrFree(paid.amount, paid.currency) : null,
		result.zones ?? [],
	)
	validationResult.value = null
})
</script>

<template>
	<div class="space-y-5 pb-24">
		<EmptyState
			v-if="page.error && !usingRoster && (online || rosterReady)"
			v-bind="
				isNetworkError(page.error)
					? {
							title: 'You are offline',
							description: 'Open this page once while online, and it will work offline after.',
							icon: 'lucide-wifi-off',
						}
					: {
							title: 'Access denied',
							description: serverErrorMessage(page.error),
							icon: 'lucide-shield-x',
						}
			"
		/>

		<template v-else>
			<!-- What the desk must be sure of: which event, when and where, and how far along. -->
			<header class="space-y-3">
				<h1
					v-if="info"
					class="line-clamp-2 text-2xl font-semibold tracking-tight text-ink-gray-9 [overflow-wrap:anywhere]"
					:title="info.title ?? undefined"
				>
					{{ info.title }}
				</h1>
				<div v-else class="h-8 w-64 max-w-full animate-pulse rounded-4 bg-surface-gray-2" />

				<p v-if="info" class="flex min-w-0 items-center gap-1.5 text-base text-ink-gray-5">
					<template v-if="isLiveNow">
						<span class="buzz-event-card-live shrink-0"
							><span class="live-dot" aria-hidden="true" />{{ __("Live") }}</span
						>
						<span v-if="hours" class="shrink-0 whitespace-nowrap">· {{ hours }}</span>
					</template>
					<span v-else class="shrink-0 whitespace-nowrap">{{ startsAt }}</span>
					<template v-if="info.venue">
						<span class="shrink-0">·</span>
						<span class="truncate" :title="info.venue">{{ info.venue }}</span>
					</template>
				</p>

				<p
					v-if="info && total"
					class="flex min-w-0 items-center gap-1 text-base tabular-nums text-ink-gray-5"
				>
					<span class="shrink-0 whitespace-nowrap"
						><span class="font-semibold text-ink-gray-9">{{ formatCount(checkedInCount) }}</span> of
						{{ formatCount(total) }} checked in</span
					>
					<template v-if="zones.length > 1">
						<span class="shrink-0">at</span>
						<CheckInZoneSelect v-model="selectedZone" :zones="zones" any-zone />
					</template>
				</p>

				<p
					v-if="connection"
					class="flex items-center gap-1.5 text-sm text-ink-gray-6"
					role="status"
				>
					<span class="size-1.5 shrink-0 rounded-full bg-surface-amber-6" aria-hidden="true" />
					{{ connection }}
				</p>
			</header>

			<div ref="scanButton">
				<Button
					variant="solid"
					size="lg"
					:icon-left="scanning ? 'lucide-x' : 'lucide-scan-line'"
					:label="scanning ? 'Close scanner' : 'Scan tickets'"
					class="!h-12 w-full transition-transform duration-150 ease-[cubic-bezier(0.23,1,0.32,1)] active:scale-[0.98] motion-reduce:transition-none"
					@click="scanning = !scanning"
				/>
			</div>

			<Transition name="shutter">
				<QRScanner v-if="scanning" :paused="guestOpen" />
			</Transition>

			<div v-if="total || shownSearch" class="flex gap-2">
				<TextInput
					v-model="search"
					class="min-w-0 flex-1"
					type="search"
					size="md"
					placeholder="Search name, email or ticket"
					aria-label="Search guests"
				>
					<template #prefix>
						<Icon icon="lucide-search" class="size-4 text-ink-gray-5" />
					</template>
					<template #suffix>
						<LoadingText v-if="reloading && search.trim()" text="Searching" class="!text-sm" />
					</template>
				</TextInput>
				<Dropdown :options="tabMenu" align="end">
					<Button
						size="md"
						icon-left="lucide-list-filter"
						:label="tabLabel"
						class="shrink-0"
						:aria-label="`Show: ${tabLabel}`"
					/>
				</Dropdown>
			</div>

			<ul v-if="initialLoading" class="flex flex-col gap-2" aria-busy="true">
				<li
					v-for="row in 6"
					:key="row"
					class="h-[62px] animate-pulse rounded-[14px] bg-surface-gray-1"
				/>
			</ul>

			<div
				v-else
				class="transition-opacity duration-150 ease-out motion-reduce:transition-none"
				:class="{ 'opacity-50': reloading }"
				:aria-busy="reloading"
			>
				<ul v-if="rows.length" class="flex flex-col gap-2">
					<CheckInGuestRow
						v-for="guest in rows"
						:key="guest.name"
						:guest="guest"
						:busy="busyTicket === guest.name && !guestOpen"
						@open="openGuest(guest)"
						@check-in="checkIn(guest.name)"
					/>
					<li v-if="loadingMore" class="h-[62px] animate-pulse rounded-[14px] bg-surface-gray-1" />
				</ul>

				<EmptyState v-else v-bind="emptyState">
					<template v-if="shownSearch" #default>
						<Button label="Clear search" @click="search = ''" />
					</template>
				</EmptyState>
			</div>

			<div ref="sentinel" aria-hidden="true" />

			<!-- On a phone, once the list scrolls Scan away, it floats where the thumb rests. -->
			<div
				v-if="isMobile && !scanInView"
				class="pointer-events-none fixed inset-x-4 bottom-[calc(1.5rem+env(safe-area-inset-bottom))] z-20 flex justify-center"
			>
				<Button
					class="pointer-events-auto shadow-lg transition-transform duration-150 ease-[cubic-bezier(0.23,1,0.32,1)] active:scale-[0.97] motion-reduce:transition-none"
					variant="solid"
					size="lg"
					:icon-left="scanning ? 'lucide-x' : 'lucide-scan-line'"
					:label="scanning ? 'Close' : 'Scan'"
					@click="scanning = !scanning"
				/>
			</div>
		</template>

		<GuestCheckInDialog
			v-model:open="guestOpen"
			:guest="selectedGuest"
			:payment="payment"
			:busy="busyTicket === selectedGuest?.name"
			:error="actionError"
			:zones="zoneStatuses"
			:zone="zone"
			@check-in="selectedGuest && checkIn(selectedGuest.name, $event)"
			@undo="selectedGuest && undoCheckIn(selectedGuest.name, $event)"
		/>
	</div>
</template>

<style scoped>
.shutter-enter-active {
	transition:
		grid-template-rows 350ms cubic-bezier(0.23, 1, 0.32, 1),
		clip-path 500ms cubic-bezier(0.23, 1, 0.32, 1);
}
.shutter-leave-active {
	transition:
		grid-template-rows 250ms ease-in,
		clip-path 200ms ease-in;
}
.shutter-enter-from,
.shutter-leave-to {
	grid-template-rows: 0fr;
	clip-path: circle(0% at 50% 50%);
}
@media (prefers-reduced-motion: reduce) {
	.shutter-enter-active,
	.shutter-leave-active {
		transition: none;
	}
}
</style>
