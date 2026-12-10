<script setup lang="ts">
import { useLocalStorage, useOnline } from "@vueuse/core"
import { Icon, Spinner, TabButtons, TextInput, dayjs, useCall } from "frappe-ui"
import { computed, onMounted, ref, watch } from "vue"

import EmptyState from "@/components/common/EmptyState.vue"
import SectionHeader from "@/components/common/SectionHeader.vue"
import { useCheckInApp } from "@/composables/useCheckInApp"
import { type OfflineSavedEvent, savedOfflineEvents } from "@/composables/useOfflineCheckIn"
import { isLive } from "@/utils/offlineCheckIn"

import { type CheckInEvent, type CheckInTab, tabOf } from "./checkInEvents"
import InstallTile from "./InstallTile.vue"
import LiveEventCard from "./LiveEventCard.vue"
import UpNextList from "./UpNextList.vue"

const emit = defineEmits<{ open: [event: CheckInEvent]; scan: [event: CheckInEvent] }>()

// Only the events whose team the user works the front desk for.
const eventsResource = useCall<CheckInEvent[]>({
	url: "/api/v2/method/buzz.api.checkin.get_checkin_events",
})

// Offline, the events saved on this device stand in, without their figures.
const online = useOnline()
const offlineEvents = ref<OfflineSavedEvent[]>([])
onMounted(() => savedOfflineEvents().then((items) => (offlineEvents.value = items)))
watch(online, (now) => now && eventsResource.fetch())

const events = computed<CheckInEvent[]>(() => {
	if (eventsResource.data) return eventsResource.data
	if (!online.value || eventsResource.error)
		return offlineEvents.value.map((event) => ({
			...event,
			venue: null,
			medium: null,
			banner_image: null,
			team_name: null,
			team_logo: null,
			is_live: isLive(event),
			registered: 0,
			checked_in: 0,
		}))
	return []
})

const { canInstall, install } = useCheckInApp()
const installDismissed = useLocalStorage("buzz-check-in-install-dismissed", false)

const tab = ref<CheckInTab>("all")
const search = ref("")
const counts = computed(() => {
	const tally: Record<CheckInTab, number> = {
		all: events.value.length,
		live: 0,
		today: 0,
		upcoming: 0,
	}
	for (const event of events.value) tally[tabOf(event)]++
	return tally
})
const tabs: { value: CheckInTab; label: string }[] = [
	{ value: "all", label: __("All") },
	{ value: "live", label: __("Live") },
	{ value: "today", label: __("Today") },
	{ value: "upcoming", label: __("Upcoming") },
]

const shown = computed(() => {
	const term = search.value.trim().toLowerCase()
	return events.value.filter(
		(event) =>
			(tab.value === "all" || tabOf(event) === tab.value) &&
			(!term || event.title.toLowerCase().includes(term)),
	)
})
const live = computed(() => shown.value.filter((event) => event.is_live))
const later = computed(() => shown.value.filter((event) => !event.is_live))

const today = dayjs().format("dddd, D MMMM")

function clearFilters() {
	tab.value = "all"
	search.value = ""
}
</script>

<template>
	<div class="buzz-event-card-list w-full space-y-6 pb-8">
		<header>
			<p class="text-[13px] font-medium text-ink-gray-5">{{ today }}</p>
			<h1 class="text-[34px] font-bold leading-[1.1] tracking-[-0.02em] text-ink-gray-9">
				{{ __("Check-in") }}
			</h1>
		</header>

		<InstallTile
			v-if="canInstall && !installDismissed"
			@install="install"
			@dismiss="installDismissed = true"
		/>

		<div
			v-if="eventsResource.loading && !events.length"
			class="flex min-h-[40vh] items-center justify-center"
		>
			<Spinner class="size-6" />
		</div>

		<EmptyState
			v-else-if="!events.length"
			icon="lucide-calendar-x"
			:title="__('No events to check in')"
			:description="__('Published events you host or staff will show up here.')"
			:action="{
				label: __('Refresh'),
				variant: 'subtle',
				onClick: () => eventsResource.fetch(),
			}"
		/>

		<template v-else>
			<div class="check-in-toolbar flex flex-col gap-2">
				<div class="-mx-1 overflow-x-auto px-1">
					<TabButtons v-model="tab" :options="tabs" class="w-max">
						<template #suffix="{ button }">
							<span class="tabular-nums text-ink-gray-4">
								{{ counts[button.value as CheckInTab] }}
							</span>
						</template>
					</TabButtons>
				</div>
				<TextInput
					v-model="search"
					class="check-in-search"
					type="search"
					size="sm"
					:placeholder="__('Search events')"
					:aria-label="__('Search events')"
				>
					<template #prefix>
						<Icon icon="lucide-search" class="size-3.5 text-ink-gray-4" />
					</template>
				</TextInput>
			</div>

			<EmptyState
				v-if="!shown.length"
				icon="lucide-search-x"
				:title="__('No matching events')"
				:description="__('Try a different search or filter.')"
				:action="{ label: __('Clear filters'), variant: 'subtle', onClick: clearFilters }"
			/>

			<div v-else class="space-y-8">
				<section v-if="live.length" class="space-y-3">
					<SectionHeader :title="__('Live now')" :count="live.length" class="[&_h2]:text-base" />
					<div class="grid gap-3">
						<LiveEventCard
							v-for="event in live"
							:key="event.name"
							:event="event"
							@open="emit('open', event)"
							@scan="emit('scan', event)"
						/>
					</div>
				</section>

				<section v-if="later.length" class="space-y-3">
					<SectionHeader :title="__('Up next')" :count="later.length" class="[&_h2]:text-base" />
					<UpNextList :events="later" @open="emit('open', $event)" />
				</section>
			</div>
		</template>
	</div>
</template>

<style scoped>
@container (min-width: 600px) {
	.check-in-toolbar {
		flex-direction: row;
		align-items: center;
		justify-content: space-between;
	}

	.check-in-search {
		width: 15rem;
	}
}
</style>
