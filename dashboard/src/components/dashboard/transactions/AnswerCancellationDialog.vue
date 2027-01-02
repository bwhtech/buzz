<script setup lang="ts">
import { Button, Checkbox, Dialog, ErrorMessage, toast } from "frappe-ui"
import { computed, ref, watch } from "vue"

import { useMoney } from "@/composables/useMoney"
import { useMoneyAction } from "@/composables/useMoneyAction"
import type {
	CancellationAnswer,
	OpenCancellationRequest,
	TransactionDetail,
	TransactionRefunding,
} from "@/types"
import { pluralize } from "@/utils/pluralize"
import { sumAmounts, toMinorUnits } from "@/utils/refundAmounts"

const props = defineProps<{
	accept: boolean
	event: string
	transaction: TransactionDetail
	refunding: TransactionRefunding
	request: OpenCancellationRequest
}>()

const isOpen = defineModel<boolean>({ required: true })
const emit = defineEmits<{ changed: [] }>()

const understood = ref(false)
const { send, sending, error, attempted, reset } = useMoneyAction<
	CancellationAnswer,
	{ event: string; request: string; accept: boolean; without_refund: boolean }
>("answer_cancellation_request")

const format = useMoney()
const money = (amount: number) => format(amount, props.transaction.currency)

const tickets = computed(() =>
	props.transaction.tickets.filter(
		(ticket) => props.request.full_booking || props.request.tickets.includes(ticket.name),
	),
)

// Sent for this request already, when its tickets could not be cancelled then.
const alreadyRefunded = computed(() =>
	props.transaction.refunds.find(
		(refund) => refund.cancellation_request === props.request.name && refund.status === "Processed",
	),
)

const refundable = computed(() => {
	const names = tickets.value.map((ticket) => ticket.name)
	return props.refunding.tickets.filter((row) => names.includes(row.ticket))
})
const unrefunded = computed(() => tickets.value.length - refundable.value.length)
// Null where the server's sum could differ from the ticket shares by rounding.
const exactAmount = computed(() => {
	const { currency, tickets: live } = props.transaction
	const { remaining } = props.refunding
	if (!refundable.value.length) return null
	const shares = sumAmounts(
		refundable.value.map((row) => row.amount),
		currency,
	)
	if (toMinorUnits(shares, currency) >= toMinorUnits(remaining, currency)) return remaining
	return refundable.value.length < live.length ? shares : null
})

const kind = computed(() => {
	if (!props.accept) return "decline"
	if (alreadyRefunded.value) return "refunded"
	if (!props.refunding.can_refund) return "noRefund"
	// Nothing to pay back: the tickets are cancelled at once.
	return exactAmount.value === 0 ? "free" : "refund"
})

// The server refuses a refund that no requested ticket can take part in.
const stuck = computed(() => kind.value === "refund" && !refundable.value.length)
// Accepting with a refund, even of nothing, cancels only the refundable tickets.
const partial = computed(() => kind.value === "refund" || kind.value === "free")
const listed = computed(() => {
	if (!partial.value) return tickets.value
	const refunded = refundable.value.map((row) => row.ticket)
	return tickets.value.filter((ticket) => refunded.includes(ticket.name))
})

const TITLES = {
	decline: "Decline request?",
	refunded: "Cancel tickets?",
	refund: "Accept and refund?",
	noRefund: "Cancel without a refund?",
	free: "Accept cancellation?",
}
const title = computed(() => (stuck.value ? "Cannot accept" : TITLES[kind.value]))
const label = computed(() => {
	if (stuck.value || kind.value === "free") return "Accept"
	if (kind.value === "decline") return "Decline request"
	if (kind.value !== "refund") return "Cancel tickets"
	return exactAmount.value === null ? "Accept and refund" : `Refund ${money(exactAmount.value)}`
})
const blocked = computed(() => stuck.value || (kind.value === "noRefund" && !understood.value))

watch(isOpen, (open) => {
	// A failed attempt may still have changed the booking; read it again once the error is read.
	if (!open) return attempted.value && emit("changed")
	understood.value = false
	reset()
})

function outcomeMessage({ outcome, amount, refund_status }: CancellationAnswer) {
	if (outcome === "declined") return "Request declined. The tickets stay valid."
	if (outcome === "cancelled") return "Tickets cancelled. No money was sent."
	if (refund_status === "Processed") return `Refunded ${money(amount)} and cancelled the tickets`
	return `Refund of ${money(amount)} started. Tickets are cancelled once it goes through.`
}

async function submit() {
	if (blocked.value) return
	const result = await send({
		event: props.event,
		request: props.request.name,
		accept: props.accept,
		without_refund: kind.value === "noRefund",
	})
	if (!result) return
	if (result.refund_status === "Failed") {
		error.value = "The refund failed. The request is still open. Try again later."
		return
	}
	toast.success(outcomeMessage(result))
	// Closing reports the change.
	isOpen.value = false
}
</script>

<template>
	<Dialog v-model="isOpen" :title="title" :dismissible="!sending">
		<div class="space-y-3 text-p-base text-ink-gray-7">
			<p v-if="kind === 'decline'">The tickets stay valid and the buyer gets an email.</p>
			<p v-else-if="stuck">
				None of the requested tickets can be refunded. They are checked in or already being
				refunded. Decline the request instead.
			</p>

			<template v-else>
				<template v-if="kind === 'noRefund'">
					<div role="alert" class="rounded-5 bg-surface-red-1 p-3 font-medium text-ink-red-4">
						The tickets are cancelled, and Buzz sends no money back to the buyer.
					</div>
					<p>{{ refunding.reason }}</p>
				</template>

				<p v-if="kind === 'refund'">These tickets are cancelled once the refund goes through:</p>
				<p v-else>These tickets are cancelled now:</p>
				<ul class="max-h-40 list-disc overflow-y-auto pl-5">
					<li v-for="ticket in listed" :key="ticket.name" class="break-words">
						{{ ticket.attendee_name || ticket.attendee_email || ticket.name }}
						<template v-if="ticket.ticket_type"> · {{ ticket.ticket_type }}</template>
					</li>
				</ul>

				<p v-if="partial && unrefunded > 0">
					{{ pluralize(unrefunded, "other requested ticket") }}
					{{ unrefunded === 1 ? "is" : "are" }} not part of this. Checked-in tickets and tickets
					already being refunded are left out.
				</p>

				<template v-if="kind === 'refund'">
					<p v-if="exactAmount !== null">{{ money(exactAmount) }} goes back to the buyer.</p>
					<p v-else>The money for these tickets goes back to the buyer.</p>
					<p>You can’t undo this.</p>
				</template>
				<p v-else-if="kind === 'free'">These tickets were free, so no money goes back.</p>
				<p v-else-if="alreadyRefunded">
					{{ money(alreadyRefunded.amount) }} is already refunded for this request. No more money is
					sent.
				</p>
				<Checkbox
					v-else
					v-model="understood"
					label="I understand that Buzz sends no money back"
					:disabled="sending"
				/>
			</template>

			<ErrorMessage :message="error" />
		</div>

		<template #actions="{ close }">
			<div class="flex flex-wrap gap-2">
				<Button
					variant="solid"
					:theme="kind === 'refund' ? 'gray' : 'red'"
					:label="label"
					:loading="sending"
					:disabled="blocked"
					@click="submit"
				/>
				<Button variant="outline" label="Go back" :disabled="sending" @click="close" />
			</div>
		</template>
	</Dialog>
</template>
