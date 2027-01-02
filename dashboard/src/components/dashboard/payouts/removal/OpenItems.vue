<script setup lang="ts">
import { computed } from "vue"

import { useMoney } from "@/composables/useMoney"
import type { PayoutRemoval } from "@/types"
import {
	askedEvents,
	bankLabel,
	endedHoldLabel,
	heldEvents,
	moneyLabel,
	removalMoment,
	requestsLabel,
} from "@/utils/payoutRemoval"

import TransactionsButton from "./TransactionsButton.vue"

// What must finish before the account can go. Each row says what is left and who acts on it.
const props = defineProps<{ removal: PayoutRemoval }>()
const money = useMoney()
const when = computed(() => removalMoment(props.removal.remove_at))
const held = computed(() => heldEvents(props.removal))
const asked = computed(() => askedEvents(props.removal))

const requestsTitle = computed(() => {
	const count = props.removal.open_requests
	if (!count) return __("No open cancellation requests")
	return count === 1
		? __("1 open cancellation request")
		: __("{0} open cancellation requests", [String(count)])
})
const refundBy = (holdUntil: string) =>
	endedHoldLabel(holdUntil) ?? __("Refund by {0}", [removalMoment(holdUntil).date])
</script>

<template>
	<ul class="divide-y divide-outline-gray-1">
		<li class="flex items-start gap-3 py-2.5">
			<span
				class="mt-0.5 size-4 shrink-0"
				:class="
					removal.open_requests
						? 'lucide-circle-dashed text-ink-amber-7'
						: 'lucide-circle-check text-ink-green-6'
				"
				aria-hidden="true"
			/>
			<div class="min-w-0 flex-1">
				<p class="text-base text-ink-gray-8">{{ requestsTitle }}</p>
				<p v-if="removal.open_requests" class="mt-1 text-pretty text-p-sm text-ink-gray-5">
					{{
						when.isDue
							? __("We can’t remove the account until they’re answered.")
							: __("Answer before {0}.", [when.date])
					}}
				</p>
				<p
					v-for="event in asked"
					:key="event.name"
					class="mt-2 flex items-center gap-x-3 text-sm text-ink-gray-7"
				>
					<span class="min-w-0 flex-1"
						>{{ event.title }}, {{ requestsLabel(event.open_requests) }}</span
					>
					<TransactionsButton :event-id="event.name" :title="event.title" />
				</p>
			</div>
		</li>
		<li class="flex items-start gap-3 py-2.5">
			<span
				class="mt-0.5 size-4 shrink-0"
				:class="
					removal.money_on_hold.length
						? 'lucide-clock text-ink-gray-5'
						: 'lucide-circle-check text-ink-green-6'
				"
				aria-hidden="true"
			/>
			<div class="min-w-0 flex-1">
				<p class="text-base text-ink-gray-8">
					{{
						removal.money_on_hold.length
							? __("We’ll send you {0}", [moneyLabel(removal.money_on_hold, money)])
							: __("No money left to send you")
					}}
				</p>
				<template v-if="removal.money_on_hold.length">
					<p class="mt-1 text-pretty text-p-sm text-ink-gray-5">
						{{
							__("It goes to {0}. Refund tickets before we send it.", [bankLabel(removal.account)])
						}}
					</p>
					<p
						v-for="event in held"
						:key="event.name"
						class="mt-2 flex items-center gap-x-3 text-sm text-ink-gray-7"
					>
						<span class="flex min-w-0 flex-1 flex-wrap justify-between gap-x-3 gap-y-1">
							<span>{{ event.title }}, {{ moneyLabel(event.money_on_hold, money) }}</span>
							<span v-if="event.hold_until" class="shrink-0 tabular-nums text-ink-gray-5">
								{{ refundBy(event.hold_until) }}
							</span>
						</span>
						<TransactionsButton :event-id="event.name" :title="event.title" />
					</p>
				</template>
			</div>
		</li>
	</ul>
</template>
