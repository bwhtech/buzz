<script setup lang="ts">
import { Avatar } from "frappe-ui"
import { computed } from "vue"

import type { CoHostedEvent } from "@/types"
import { dayLabel, rangeLabel } from "@/utils/dateLabels"
import { EVENT_SECTIONS } from "@/utils/eventSections"

const props = defineProps<{ event: CoHostedEvent }>()

const dates = computed(() => {
	const { start_date: start, end_date: end } = props.event
	if (!start) return __("Date to be announced")
	return end && end !== start ? rangeLabel(start, end) : dayLabel(start)
})

const grants = computed(() =>
	EVENT_SECTIONS.filter((section) => props.event.access[section.key])
		.map((section) => `${__(section.label)}: ${__(props.event.access[section.key] ?? "")}`)
		.join(", "),
)
</script>

<template>
	<li class="flex items-center justify-between gap-4 py-3">
		<div class="flex min-w-0 items-center gap-3">
			<Avatar
				shape="square"
				size="lg"
				:image="event.host?.logo ?? undefined"
				:label="event.host?.label ?? event.title"
			/>
			<div class="min-w-0">
				<a
					v-if="event.route"
					:href="`/${event.route}`"
					target="_blank"
					class="block truncate text-base font-medium text-ink-gray-8 hover:underline"
				>
					{{ event.title }}
				</a>
				<span v-else class="block truncate text-base font-medium text-ink-gray-8">{{
					event.title
				}}</span>
				<span class="block truncate text-sm text-ink-gray-5">
					{{ [event.host?.label, dates].filter(Boolean).join(" · ") }}
				</span>
				<span class="block truncate text-sm text-ink-gray-5">
					{{ grants ? __("Can manage {0}", [grants]) : __("Listed as a co-host only") }}
				</span>
			</div>
		</div>
		<div class="flex shrink-0 gap-2">
			<slot />
		</div>
	</li>
</template>
