<script setup lang="ts">
import { Button } from "frappe-ui"
import { computed } from "vue"

import type { PayoutRemoval } from "@/types"
import { eventsLabel, liveEvents } from "@/utils/payoutRemoval"

import RemovalEventList from "./RemovalEventList.vue"

const props = defineProps<{ removal: PayoutRemoval; gateway: string }>()
defineEmits<{ setup: [] }>()

const events = computed(() => liveEvents(props.removal))
const detail = computed(() =>
	events.value.length
		? __("Set up payouts. Registration reopens for {0} once {1} approves your account.", [
				eventsLabel(events.value.length),
				props.gateway,
			])
		: __("Set up payouts to sell paid tickets again."),
)
</script>

<template>
	<div class="overflow-hidden rounded-5 border border-outline-gray-2">
		<div class="flex flex-wrap items-center gap-4 p-5">
			<span
				class="grid size-10 shrink-0 place-items-center rounded-5 bg-surface-gray-2 text-ink-gray-6"
			>
				<span class="lucide-landmark size-5" aria-hidden="true" />
			</span>
			<div class="min-w-56 flex-1" role="status">
				<p class="text-base font-medium text-ink-gray-9">
					{{ __("We removed your payout account") }}
				</p>
				<p class="mt-1 text-pretty text-p-sm text-ink-gray-5">{{ detail }}</p>
			</div>
			<Button variant="solid" :label="__('Set Up Payouts')" @click="$emit('setup')" />
		</div>
		<div v-if="events.length" class="border-t border-outline-gray-1 p-5">
			<RemovalEventList :events="events" />
		</div>
	</div>
</template>
