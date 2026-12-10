<script setup lang="ts">
import { Button } from "frappe-ui"

import EventCard from "@/components/dashboard/events/EventCard.vue"

import { type CheckInEvent, arrivalShare, formatCount, toCardEvent } from "./checkInEvents"

defineProps<{ event: CheckInEvent }>()
const emit = defineEmits<{ open: []; scan: [] }>()
</script>

<template>
	<EventCard
		:event="toCardEvent(event)"
		layout="row"
		live
		class="check-in-live-card"
		@open="emit('open')"
	>
		<template #stats>
			<div class="space-y-2 text-sm tabular-nums">
				<p class="flex items-baseline justify-between gap-2 text-ink-gray-5">
					<span v-if="event.registered">
						<span class="font-medium text-ink-gray-9">{{ formatCount(event.checked_in) }}</span>
						{{ __("of {0} checked in", [formatCount(event.registered)]) }}
					</span>
					<span v-else>{{ __("No registrations yet") }}</span>
					<span v-if="event.registered">{{ arrivalShare(event) }}%</span>
				</p>
				<div class="h-1 overflow-hidden rounded-full bg-surface-gray-2">
					<div
						class="check-in-live-fill h-full origin-left rounded-full bg-surface-green-6"
						:style="{ transform: `scaleX(${arrivalShare(event) / 100})` }"
					/>
				</div>
			</div>
		</template>

		<template #actions>
			<Button
				variant="solid"
				size="lg"
				icon-left="lucide-scan-line"
				:label="__('Scan tickets')"
				class="w-full"
				@click="emit('scan')"
			/>
			<Button
				variant="subtle"
				size="lg"
				icon-left="lucide-users"
				:label="__('Guest list')"
				class="w-full"
				@click="emit('open')"
			/>
		</template>
	</EventCard>
</template>

<style>
/* The row card at full strength: banner left at 2:1, large actions under the figures. */
.check-in-live-card.buzz-event-card[data-layout="row"]:has(> .buzz-event-card-stats) {
	grid-template-areas:
		"cover body"
		"cover stats"
		"cover actions";
	grid-template-columns: minmax(0, 5fr) minmax(0, 6fr);
	grid-template-rows: auto auto 1fr;
	gap: 16px 24px;
	padding: 16px;
	border-color: var(--outline-gray-2);
	font-size: 14px;
}

.check-in-live-card .buzz-event-card-cover {
	border-radius: var(--radius-5);
}

.check-in-live-card .buzz-event-card-title {
	font-size: 20px;
	line-height: 1.25;
	letter-spacing: -0.01em;
}

.check-in-live-card .buzz-event-card-stats {
	align-self: start;
}

.check-in-live-card.buzz-event-card .buzz-event-card-actions {
	display: grid;
	grid-template-columns: 2fr 1fr;
	align-self: end;
	gap: 8px;
}

.check-in-live-fill {
	transition: transform 300ms cubic-bezier(0.23, 1, 0.32, 1);
}

@container (max-width: 560px) {
	.check-in-live-card.buzz-event-card[data-layout="row"]:has(> .buzz-event-card-stats) {
		grid-template-areas:
			"cover"
			"body"
			"stats"
			"actions";
		grid-template-columns: minmax(0, 1fr);
		grid-template-rows: auto;
		gap: 14px;
	}

	.check-in-live-card.buzz-event-card .buzz-event-card-actions {
		padding-top: 0;
	}
}

@media (prefers-reduced-motion: reduce) {
	.check-in-live-fill {
		transition: none;
	}
}
</style>
