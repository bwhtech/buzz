<script setup lang="ts">
import { useElementVisibility } from "@vueuse/core"
import { ErrorMessage, LoadingIndicator, Select, TextInput, dayjs, dayjsLocal } from "frappe-ui"
import { computed, ref, watchEffect } from "vue"

import EmptyState from "@/components/common/EmptyState.vue"
import SectionHeader from "@/components/common/SectionHeader.vue"
import TagBadge from "@/components/common/tags/TagBadge.vue"
import { useEventCheckIns } from "@/composables/useEventCheckIns"
import type { EventCheckIn, FrappeError, GuestZone } from "@/types"

// Every scan, newest first, broken by day like a timeline. A row opens its guest.
const props = defineProps<{ event: string; zones: GuestZone[] }>()
const emit = defineEmits<{ open: [ticket: string] }>()

const zone = ref("")
const date = ref("")
const search = ref("")
const { checkIns, page, loadMore, reload, loadingFirstPage, loadingMore } = useEventCheckIns(
	props.event,
	{ zone, date, search },
)
defineExpose({ reload })

const dayLabel = (value: string) => {
	const day = dayjs(value)
	if (day.isToday()) return __("Today")
	if (day.isSame(dayjs().subtract(1, "day"), "day")) return __("Yesterday")
	return day.format("ddd D MMM")
}

const zoneOptions = computed(() => [
	{ value: "", label: __("All zones") },
	...props.zones.map((row) => ({ value: row.name, label: row.title })),
])
const dayOptions = computed(() => [
	{ value: "", label: __("All days") },
	...(page.data?.days ?? []).map((day) => ({ value: day.date, label: dayLabel(day.date) })),
])
const dayCounts = computed(
	() => new Map((page.data?.days ?? []).map((day) => [day.date, day.count])),
)

const groups = computed(() => {
	const byDate = new Map<string, EventCheckIn[]>()
	for (const row of checkIns.value) byDate.set(row.date, [...(byDate.get(row.date) ?? []), row])
	return [...byDate].map(([day, rows]) => ({ day, rows }))
})

const isFiltered = computed(() => Boolean(zone.value || date.value || search.value.trim()))
const total = computed(() => (page.data?.days ?? []).reduce((sum, day) => sum + day.count, 0))

const sentinel = ref<HTMLElement | null>(null)
// Checked again after each page lands: a short page leaves the foot in view, and an
// observer alone only fires when it crosses into view.
const footInView = useElementVisibility(sentinel, { rootMargin: "400px" })
watchEffect(() => footInView.value && !page.loading && loadMore())

const message = (error: unknown) => (error as FrappeError | null)?.message
</script>

<template>
	<section class="space-y-3">
		<SectionHeader :title="__('Check-ins')" :count="page.data && !isFiltered ? total : null" />

		<div class="flex flex-wrap gap-2">
			<TextInput
				v-model="search"
				class="w-full sm:w-60"
				type="search"
				size="sm"
				:placeholder="__('Search by name or email')"
				:aria-label="__('Search check-ins')"
			>
				<template #prefix><span class="lucide-search size-4 text-ink-gray-5" /></template>
			</TextInput>
			<Select
				v-if="zones.length > 1"
				v-model="zone"
				size="sm"
				:aria-label="__('Zone')"
				:options="zoneOptions"
			/>
			<Select
				v-if="(page.data?.days.length ?? 0) > 1"
				v-model="date"
				size="sm"
				:aria-label="__('Day')"
				:options="dayOptions"
			/>
		</div>

		<ErrorMessage :message="message(page.error)" />

		<div v-if="loadingFirstPage && !checkIns.length" class="flex justify-center py-12">
			<LoadingIndicator class="size-5 text-ink-gray-5" />
		</div>
		<EmptyState
			v-else-if="!checkIns.length"
			icon="lucide-scan-line"
			:title="isFiltered ? __('No matching check-ins') : __('No check-ins yet')"
			:description="
				isFiltered
					? __('Try another zone, day or name.')
					: __('Guests show up here as their tickets are scanned.')
			"
		/>

		<div v-else class="space-y-5" :class="loadingFirstPage && 'opacity-60'">
			<section v-for="group in groups" :key="group.day">
				<h3
					class="sticky top-0 z-[2] flex items-center justify-between bg-surface-elevation-1 py-1.5 text-sm font-medium text-ink-gray-8"
				>
					{{ dayLabel(group.day) }}
					<span v-if="!isFiltered" class="font-normal tabular-nums text-ink-gray-5">
						{{ (dayCounts.get(group.day) ?? 0).toLocaleString() }}
					</span>
				</h3>
				<ol class="ml-[3.25rem] border-l border-outline-gray-2">
					<li v-for="row in group.rows" :key="row.name" class="relative">
						<span
							class="absolute -left-[3.25rem] top-2 w-10 text-right text-xs tabular-nums text-ink-gray-5"
						>
							{{ dayjsLocal(row.checked_in_at).format("h:mm") }}
						</span>
						<span
							class="absolute -left-[4px] top-3 size-2 rounded-full bg-surface-gray-5 ring-2 ring-[--surface-elevation-1]"
							aria-hidden="true"
						/>
						<button
							type="button"
							class="ml-2 flex w-[calc(100%-0.5rem)] items-baseline gap-2 rounded-3 px-2 py-1.5 text-left transition-colors duration-150 ease-out focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-outline-gray-4 active:bg-surface-gray-2 motion-reduce:transition-none [@media(hover:hover)]:hover:bg-surface-gray-1"
							:title="dayjsLocal(row.checked_in_at).format('D MMM YYYY, h:mm A')"
							@click="emit('open', row.ticket)"
						>
							<span class="flex min-w-0 flex-wrap items-center gap-x-1 text-base text-ink-gray-6">
								<span class="min-w-0 max-w-full truncate font-medium text-ink-gray-9" dir="auto">
									{{ row.attendee_name || __("Unnamed guest") }}
								</span>
								<span class="shrink-0">{{ __("checked in at") }}</span>
								<TagBadge
									class="min-w-0 !shrink"
									:color="row.zone_color ?? 'gray'"
									:label="row.zone_title || __('Unknown zone')"
								/>
							</span>
							<span
								v-if="row.checked_in_by"
								class="ml-auto hidden min-w-0 max-w-[35%] shrink-[2] truncate text-xs text-ink-gray-4 sm:inline"
								:title="row.checked_in_by"
							>
								{{ row.checked_in_by }}
							</span>
						</button>
					</li>
				</ol>
			</section>

			<div ref="sentinel" aria-hidden="true" />
			<div v-if="loadingMore" class="flex justify-center py-3">
				<LoadingIndicator class="size-4 text-ink-gray-5" />
			</div>
		</div>
	</section>
</template>
