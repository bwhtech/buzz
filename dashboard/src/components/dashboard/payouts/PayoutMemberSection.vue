<script setup lang="ts">
import { computed } from "vue"

import SectionHeader from "@/components/common/SectionHeader.vue"
import PayoutAccountCard from "@/components/dashboard/payouts/PayoutAccountCard.vue"
import type { EventRemoval, PayoutStatus } from "@/types"
import { removalMoment } from "@/utils/payoutRemoval"
import { memberPayoutText, type PayoutText } from "@/utils/payoutViews"

// For the team's other members: how payouts are going, without the bank account or anything to press.
const props = defineProps<{
	gateway: string
	status: PayoutStatus | null
	removal?: EventRemoval | null
}>()

function scheduledText(removal: EventRemoval): PayoutText {
	const when = removalMoment(removal.remove_at)
	const cancel = __("A team owner can cancel the removal.")
	const closed = removal.closes_event ? __("Registration is closed for this event.") : ""
	const retry = when.isDue ? __("We try again every night at {0}.", [when.time]) : ""
	return {
		title: when.isDue ? __("Payouts are ending") : __("Payouts end on {0}", [when.at]),
		detail: [closed, retry, cancel].filter(Boolean).join(" "),
	}
}

function removedText(removal: EventRemoval): PayoutText {
	const closed = removal.closes_event ? __("Registration is closed for this event.") : ""
	const inReview = props.status === "Pending" || props.status === "Approved"
	return {
		title: inReview
			? __("{0} is checking your team’s details", [props.gateway])
			: __("Payouts aren’t set up yet"),
		detail: [closed, inReview ? "" : __("Ask a team owner to add a bank account.")]
			.filter(Boolean)
			.join(" "),
	}
}

const text = computed(() => {
	if (props.removal?.status === "Scheduled") return scheduledText(props.removal)
	if (props.removal) return removedText(props.removal)
	return memberPayoutText(props.status, props.gateway)
})
</script>

<template>
	<section class="space-y-3">
		<SectionHeader :title="__('Payouts')" />
		<PayoutAccountCard :status="status" :gateway="gateway" :text="text" />
	</section>
</template>
