<script setup lang="ts">
import { Button, Checkbox, Dialog, ErrorMessage, FormControl, TabButtons, toast } from "frappe-ui"
import { computed, ref, watch } from "vue"

import { useMoney } from "@/composables/useMoney"
import { useMoneyAction } from "@/composables/useMoneyAction"
import type { RefundResult, TransactionDetail, TransactionRefunding } from "@/types"
import { isWholeMinorUnits, sumAmounts, toMinorUnits } from "@/utils/refundAmounts"

const props = defineProps<{
	event: string
	transaction: TransactionDetail
	refunding: TransactionRefunding
}>()

const isOpen = defineModel<boolean>({ required: true })
const emit = defineEmits<{ changed: [] }>()

const MODES = [
	{ label: "Cancel tickets", value: "tickets" },
	{ label: "Amount only", value: "amount" },
]
const mode = ref("tickets")
const selected = ref<string[]>([])
const typed = ref("")
const { send, sending, error, attempted, reset } = useMoneyAction<
	RefundResult,
	{ event: string; booking: string; amount: number; tickets: string[] }
>("refund_transaction")

const format = useMoney()
const money = (amount: number) => format(amount, props.transaction.currency)

const picked = computed(() =>
	mode.value === "tickets"
		? props.refunding.tickets.filter((row) => selected.value.includes(row.ticket))
		: [],
)

// Every live ticket at once takes all that is left, so rounding leaves nothing behind.
const ticketsAmount = computed(() => {
	const { remaining } = props.refunding
	if (picked.value.length === props.transaction.tickets.length) return remaining
	const shares = sumAmounts(
		picked.value.map((row) => row.amount),
		props.transaction.currency,
	)
	return Math.min(shares, remaining)
})

const amount = computed(() => {
	if (mode.value === "amount") return Number(typed.value) || 0
	return picked.value.length ? ticketsAmount.value : 0
})

const amountProblem = computed(() => {
	const { currency } = props.transaction
	if (mode.value !== "amount" || typed.value === "") return ""
	if (amount.value <= 0) return "Enter an amount above zero."
	if (!isWholeMinorUnits(amount.value, currency)) return "Use fewer decimal places."
	if (toMinorUnits(amount.value, currency) > toMinorUnits(props.refunding.remaining, currency))
		return `You can refund up to ${money(props.refunding.remaining)}.`
	return ""
})

const ready = computed(() => amount.value > 0 && !amountProblem.value)

function toggle(ticket: string, on: boolean) {
	selected.value = on
		? [...selected.value, ticket]
		: selected.value.filter((name) => name !== ticket)
}

watch(isOpen, (open) => {
	// A failed attempt may still have changed the booking; read it again once the error is read.
	if (!open) return attempted.value && emit("changed")
	mode.value = props.refunding.tickets.length ? "tickets" : "amount"
	selected.value = []
	typed.value = ""
	reset()
})

async function submit() {
	if (!ready.value) return
	const sent = money(amount.value)
	const result = await send({
		event: props.event,
		booking: props.transaction.name,
		amount: amount.value,
		tickets: picked.value.map((row) => row.ticket),
	})
	if (!result) return
	if (result.status === "Failed") {
		error.value = "The refund failed. Try again later."
		return
	}
	toast.success(result.status === "Processed" ? `Refunded ${sent}` : `Refund of ${sent} started`)
	// Closing reports the change.
	isOpen.value = false
}
</script>

<template>
	<Dialog v-model="isOpen" title="Refund buyer" :dismissible="!sending">
		<form id="refund-form" class="space-y-4" @submit.prevent="submit">
			<TabButtons v-if="refunding.tickets.length" v-model="mode" :options="MODES" />

			<fieldset v-if="mode === 'tickets'" class="space-y-3" :disabled="sending">
				<legend class="text-p-base text-ink-gray-6">
					Selected tickets are cancelled once the refund goes through.
				</legend>
				<div class="max-h-60 space-y-2 overflow-y-auto p-1">
					<Checkbox
						v-for="row in refunding.tickets"
						:key="row.ticket"
						:model-value="selected.includes(row.ticket)"
						:label="
							[row.attendee || row.ticket, row.ticket_type, money(row.amount)]
								.filter(Boolean)
								.join(' · ')
						"
						@update:model-value="toggle(row.ticket, Boolean($event))"
					/>
				</div>
			</fieldset>

			<div v-else class="space-y-3">
				<p class="text-p-base text-ink-gray-6">
					No tickets are cancelled. You can refund up to {{ money(refunding.remaining) }}.
				</p>
				<FormControl
					v-model="typed"
					type="number"
					inputmode="decimal"
					min="0"
					step="any"
					:label="`Amount (${transaction.currency || 'INR'})`"
					:disabled="sending"
				/>
			</div>

			<p class="text-p-base text-ink-gray-6">
				The money goes back to the buyer. You can’t undo this.
			</p>
			<ErrorMessage :message="amountProblem || error" />
		</form>

		<template #actions="{ close }">
			<div class="flex flex-wrap gap-2">
				<Button
					variant="solid"
					type="submit"
					form="refund-form"
					:label="ready ? `Refund ${money(amount)}` : 'Refund'"
					:loading="sending"
					:disabled="!ready"
				/>
				<Button variant="outline" label="Go back" :disabled="sending" @click="close" />
			</div>
		</template>
	</Dialog>
</template>
