<script setup lang="ts">
import { useElementVisibility } from "@vueuse/core"
import { useRouteQuery } from "@vueuse/router"
import { ErrorMessage, LoadingIndicator, dayjsLocal } from "frappe-ui"
import { computed, ref, watchEffect } from "vue"

import EmptyState from "@/components/common/EmptyState.vue"
import { ListFilters } from "@/components/common/filters"
import SectionHeader from "@/components/common/SectionHeader.vue"
import TagBadge from "@/components/common/tags/TagBadge.vue"
import { useEventCheckIns } from "@/composables/useEventCheckIns"
import { useEventDays } from "@/composables/useEventDays"
import { useListQuery } from "@/composables/useListQuery"
import type { EventCheckIn, FrappeError } from "@/types"

import CheckInDayPicker from "./CheckInDayPicker.vue"
import CheckInExportMenu from "./CheckInExportMenu.vue"

// Every scan, newest first, broken by day like a timeline. A row opens its guest.
// The event's dates name a scan's day after the event's own: "Day 2".
const props = defineProps<{
	event: string
	title?: string | null
	startDate?: string | null
	endDate?: string | null
}>()
const emit = defineEmits<{ open: [ticket: string] }>()

const { search, conditions } = useListQuery()
// One day of the list, kept in the URL; empty is every day.
const dayParam = useRouteQuery<string | null>("day", null)
const date = computed<string>({
	get: () => dayParam.value ?? "",
	set: (value) => (dayParam.value = value || null),
})
const { checkIns, page, loadMore, reload, loadingFirstPage, loadingMore } = useEventCheckIns(
	props.event,
	{ conditions, date, search },
)
defineExpose({ reload })

const {
	days: eventDays,
	dayName,
	dayLabel,
} = useEventDays(
	() => props.startDate,
	() => props.endDate,
)

const dayCounts = computed(
	() => new Map((page.data?.days ?? []).map((day) => [day.date, day.count])),
)
const groups = computed(() => {
	const byDate = new Map<string, EventCheckIn[]>()
	for (const row of checkIns.value) byDate.set(row.date, [...(byDate.get(row.date) ?? []), row])
	return [...byDate].map(([day, rows]) => ({ day, rows }))
})

const isFiltered = computed(() =>
	Boolean(conditions.value.length || date.value || search.value.trim()),
)
// The list as shown, for exporting the same rows.
const exportQuery = computed(() => ({
	filters: JSON.stringify(conditions.value),
	date: date.value,
	search: search.value.trim(),
}))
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
		<SectionHeader :title="__('Check-ins')" :count="page.data && !isFiltered ? total : null">
			<template #actions>
				<CheckInExportMenu
					v-if="total"
					:event="event"
					:title="title"
					:query="exportQuery"
					:is-filtered="isFiltered"
					:event-days="eventDays"
					:day-name="dayName"
				/>
			</template>
		</SectionHeader>

		<ListFilters
			v-model="conditions"
			v-model:search="search"
			:fields="page.data?.filter_fields ?? []"
			:search-placeholder="__('Search name, email or ticket')"
			search-class="mr-auto w-1/2 min-w-48"
		>
			<template #after-search>
				<CheckInDayPicker
					v-if="eventDays.length > 1 || (page.data?.days.length ?? 0) > 1"
					v-model="date"
					:event-days="eventDays"
					:counts="page.data?.days ?? []"
					:day-name="dayName"
				/>
			</template>
		</ListFilters>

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
					? __('Try another filter, day or name.')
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
