<script setup lang="ts">
import { Button, dayjsLocal } from "frappe-ui"
import { computed, ref } from "vue"

import AnswerCancellationDialog from "@/components/dashboard/transactions/AnswerCancellationDialog.vue"
import type { OpenCancellationRequest, TransactionDetail, TransactionRefunding } from "@/types"
import { pluralize } from "@/utils/pluralize"

const props = defineProps<{
	event: string
	transaction: TransactionDetail
	refunding: TransactionRefunding
	request: OpenCancellationRequest
}>()

const emit = defineEmits<{ changed: [] }>()

const open = ref(false)
const accept = ref(false)
function answer(accepting: boolean) {
	accept.value = accepting
	open.value = true
}

const askedBy = computed(
	() => props.transaction.buyer.name || props.transaction.buyer.email || "The buyer",
)
const askedOn = computed(() => dayjsLocal(props.request.asked_on).format("D MMM YYYY"))
const asked = computed(() =>
	props.request.full_booking
		? "the full booking"
		: pluralize(props.request.tickets.length, "ticket"),
)
const askedNames = computed(() =>
	props.transaction.tickets
		.filter((ticket) => props.request.tickets.includes(ticket.name))
		.map((ticket) => ticket.attendee_name || ticket.attendee_email || ticket.name)
		.join(", "),
)
</script>

<template>
	<section
		class="space-y-3 rounded-5 border border-outline-gray-2 bg-surface-gray-1 p-4"
		aria-labelledby="cancellation-request-title"
	>
		<h3 id="cancellation-request-title" class="text-lg font-semibold text-ink-gray-9">
			Cancellation request
		</h3>
		<p class="text-p-base text-ink-gray-7">
			{{ askedBy }} asked on {{ askedOn }} to cancel {{ asked }}.
		</p>
		<p v-if="askedNames" class="break-words text-p-sm text-ink-gray-5">{{ askedNames }}</p>

		<p v-if="request.refund_in_progress" class="text-p-base text-ink-gray-7" role="status">
			The refund is on its way. The tickets are cancelled once it goes through.
		</p>
		<div v-else class="flex flex-wrap gap-2">
			<Button variant="solid" label="Accept" aria-haspopup="dialog" @click="answer(true)" />
			<Button variant="outline" label="Decline" aria-haspopup="dialog" @click="answer(false)" />
		</div>

		<AnswerCancellationDialog
			v-model="open"
			:accept="accept"
			:event="event"
			:transaction="transaction"
			:refunding="refunding"
			:request="request"
			@changed="emit('changed')"
		/>
	</section>
</template>
