<script setup lang="ts">
import { dayjsLocal } from "frappe-ui"
import { computed } from "vue"

import { useMoney } from "@/composables/useMoney"
import type { RemovalPreview } from "@/types"
import {
	heldEvents,
	moneyLabel,
	refundWindow,
	removalMoment,
	requestsLabel,
} from "@/utils/payoutRemoval"

import DateTile from "./DateTile.vue"
import TransactionsButton from "./TransactionsButton.vue"

const props = defineProps<{ preview: RemovalPreview }>()
const money = useMoney()
const events = computed(() => heldEvents(props.preview))
const removedOn = computed(() => removalMoment(props.preview.remove_at).date)
const localDay = (at: string) => dayjsLocal(at).format("YYYY-MM-DD")
</script>

<template>
	<ul class="divide-y divide-outline-gray-1 rounded-5 border border-outline-gray-2">
		<li v-for="event in events" :key="event.name" class="flex items-center gap-3 p-3">
			<DateTile v-if="event.hold_until" :date="localDay(event.hold_until)" />
			<span class="min-w-0 flex-1">
				<span class="block truncate text-base font-medium text-ink-gray-8">{{ event.title }}</span>
				<span v-if="event.hold_until" class="mt-1 block text-sm text-ink-gray-5">
					{{ refundWindow(event.hold_until) }}
				</span>
			</span>
			<span class="shrink-0 font-mono text-base tabular-nums text-ink-gray-8">
				{{ moneyLabel(event.money_on_hold, money) }}
			</span>
			<TransactionsButton :event-id="event.name" :title="event.title" />
		</li>
		<li v-if="preview.open_requests" class="flex items-center gap-3 p-3">
			<span
				class="grid size-10 shrink-0 place-items-center rounded-4 bg-surface-gray-2 text-ink-gray-6"
			>
				<span class="lucide-inbox size-4" aria-hidden="true" />
			</span>
			<span class="min-w-0 flex-1">
				<span class="block text-base font-medium text-ink-gray-8">
					{{ requestsLabel(preview.open_requests) }}
				</span>
				<span class="mt-1 block text-sm text-ink-gray-5">
					{{ __("Answer before {0}", [removedOn]) }}
				</span>
			</span>
		</li>
	</ul>
</template>
