<script setup lang="ts">
import { Button, ErrorMessage, Skeleton } from "frappe-ui"
import { computed } from "vue"

import { useMoney } from "@/composables/useMoney"
import { useEventTicketTypes } from "@/data/ticketTypes"
import type { TicketTypeItem } from "@/types"
import { serverErrorMessage } from "@/utils/serverError"

// Mounted when its event first opens, so tickets are asked for only then.
const props = defineProps<{ eventId: string }>()
const page = useEventTicketTypes(props.eventId)
const money = useMoney()
const tickets = computed(() => page.data?.ticket_types.filter((ticket) => ticket.is_published))

function priceLabel(ticket: TicketTypeItem) {
	const paid = ticket.prices.filter((row) => row.price > 0)
	if (!paid.length) return __("Free")
	return paid.map((row) => money(row.price, row.currency)).join(" · ")
}
</script>

<template>
	<div v-if="page.error" class="space-y-2">
		<ErrorMessage :message="serverErrorMessage(page.error)" />
		<Button :label="__('Try Again')" @click="page.reload()" />
	</div>
	<div v-else-if="!tickets" class="space-y-2" aria-busy="true">
		<span class="sr-only">{{ __("Loading tickets…") }}</span>
		<Skeleton v-for="row in 2" :key="row" class="h-5 w-full rounded-3" />
	</div>
	<p v-else-if="!tickets.length" class="text-p-sm text-ink-gray-5">
		{{ __("No tickets on sale.") }}
	</p>
	<ul v-else class="space-y-2">
		<li v-for="ticket in tickets" :key="ticket.name" class="flex items-baseline gap-3 text-base">
			<span class="min-w-0 flex-1 truncate text-ink-gray-7">{{ ticket.title }}</span>
			<span class="text-sm tabular-nums text-ink-gray-5">
				{{ __("{0} sold", [String(ticket.tickets_sold)]) }}
			</span>
			<span class="min-w-16 text-right font-mono tabular-nums text-ink-gray-8">
				{{ priceLabel(ticket) }}
			</span>
		</li>
	</ul>
</template>
