<script setup lang="ts">
import { Badge, Button } from "frappe-ui"
import { computed } from "vue"

import CopyLink from "./CopyLink.vue"
import DateRow from "./DateRow.vue"
import OverviewBanner from "./OverviewBanner.vue"
import type { EventSummary, SaveEvent } from "./overviewData"
import PlaceRow from "./PlaceRow.vue"

// The event as its share card. The banner sets the height; the words beside it fit inside.
const props = defineProps<{
	summary: EventSummary
	eventId: string
	save: SaveEvent
	canWrite: boolean
	hasTicketHolders: boolean
}>()
defineEmits<{ pickLocation: [] }>()

const detailsRoute = computed(() => ({ name: "event-details", params: { eventId: props.eventId } }))
const status = computed(() =>
	props.summary.isPublished
		? { label: "Live", theme: "green" as const }
		: { label: "Draft", theme: "gray" as const },
)
</script>

<template>
	<section
		class="hero grid items-center rounded-5 border border-outline-gray-2 bg-surface-elevation-1 p-2"
	>
		<OverviewBanner :summary="summary" :save="save" :can-write="canWrite">
			<CopyLink v-if="summary.route" :route="summary.route" />
		</OverviewBanner>
		<div class="facts flex min-w-0 flex-col self-stretch py-2 pl-4 pr-2">
			<Badge class="self-start" :label="status.label" :theme="status.theme" variant="subtle" />
			<h2
				class="mb-2.5 mt-2 truncate text-2xl font-semibold leading-tight tracking-[-0.01em] text-ink-gray-9"
				:title="summary.title"
			>
				{{ summary.title }}
			</h2>
			<div class="flex min-w-0 flex-col gap-2.5">
				<DateRow
					:summary="summary"
					:save="save"
					:can-write="canWrite"
					:has-ticket-holders="hasTicketHolders"
				/>
				<PlaceRow
					:summary="summary"
					:save="save"
					:can-write="canWrite"
					@pick-location="$emit('pickLocation')"
				/>
			</div>
			<div class="mt-auto pt-3">
				<Button
					variant="subtle"
					:label="canWrite ? 'Edit details' : 'View details'"
					:route="detailsRoute"
				/>
			</div>
		</div>
	</section>
</template>

<style scoped>
.hero {
	grid-template-columns: 60% minmax(0, 1fr);
}
@container overview (max-width: 680px) {
	.hero {
		grid-template-columns: minmax(0, 1fr);
	}
	.facts {
		padding: 16px 8px 8px;
	}
}
</style>
