<script setup lang="ts">
import "@public/themes/date_badge.css"
import { Icon } from "frappe-ui"

import DateBadge from "@/components/common/DateBadge.vue"

import {
	type CheckInEvent,
	arrivalShare,
	formatCount,
	venueLabel,
	whenLabel,
} from "./checkInEvents"

defineProps<{ events: CheckInEvent[] }>()
const emit = defineEmits<{ open: [event: CheckInEvent] }>()

const RING_RADIUS = 6
const RING_LENGTH = 2 * Math.PI * RING_RADIUS
</script>

<template>
	<div class="overflow-hidden rounded-6 border border-outline-gray-2 bg-surface-base">
		<button
			v-for="event in events"
			:key="event.name"
			type="button"
			class="check-in-up-next flex min-h-[60px] w-full items-center gap-3.5 border-b border-outline-gray-1 px-4 py-3 text-left last:border-b-0 focus-visible:outline focus-visible:-outline-offset-2 focus-visible:outline-2 focus-visible:outline-outline-gray-4"
			@click="emit('open', event)"
		>
			<DateBadge :date="event.start_date" size="sm" class="shrink-0" />
			<div class="min-w-0 flex-1 space-y-1">
				<p class="truncate text-sm font-medium text-ink-gray-9" dir="auto">{{ event.title }}</p>
				<p class="truncate text-xs tabular-nums text-ink-gray-5">
					{{ whenLabel(event) }} · {{ venueLabel(event) }}
				</p>
			</div>
			<span
				v-if="event.registered"
				class="flex shrink-0 items-center gap-2 text-xs tabular-nums text-ink-gray-5"
			>
				<svg
					viewBox="0 0 16 16"
					class="size-3.5 -rotate-90"
					role="img"
					:aria-label="__('{0}% checked in', [arrivalShare(event)])"
				>
					<circle
						cx="8"
						cy="8"
						:r="RING_RADIUS"
						fill="none"
						stroke-width="2"
						class="stroke-current text-ink-gray-2"
					/>
					<circle
						cx="8"
						cy="8"
						:r="RING_RADIUS"
						fill="none"
						stroke-width="2"
						stroke-linecap="round"
						class="stroke-current text-ink-gray-7"
						:stroke-dasharray="RING_LENGTH"
						:stroke-dashoffset="RING_LENGTH * (1 - arrivalShare(event) / 100)"
					/>
				</svg>
				<span>
					<span class="font-medium text-ink-gray-8">{{ formatCount(event.checked_in) }}</span>/{{
						formatCount(event.registered)
					}}
				</span>
			</span>
			<Icon icon="lucide-chevron-right" class="size-4 shrink-0 text-ink-gray-4" />
		</button>
	</div>
</template>

<style scoped>
.check-in-up-next {
	transition: transform 160ms cubic-bezier(0.23, 1, 0.32, 1);
}

.check-in-up-next:active {
	transform: scale(0.99);
}

@media (hover: hover) and (pointer: fine) {
	.check-in-up-next:hover {
		background-color: var(--surface-gray-1);
	}
}

@media (prefers-reduced-motion: reduce) {
	.check-in-up-next:active {
		transform: none;
	}
}
</style>
