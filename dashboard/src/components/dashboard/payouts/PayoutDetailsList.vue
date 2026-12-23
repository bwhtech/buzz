<script setup lang="ts">
import { ErrorMessage, Skeleton } from "frappe-ui"
import { computed } from "vue"

import { useSavedPayoutDetails } from "@/data/payouts"
import { serverErrorMessage } from "@/utils/serverError"

const props = defineProps<{ team: string; gateway: string }>()
const saved = useSavedPayoutDetails(props.team, props.gateway)

const rows = computed(() => {
	const details = saved.data
	if (!details) return []
	return [
		{ label: __("Legal name"), value: details.legal_name },
		{ label: __("Contact"), value: details.contact_name },
		{ label: __("Email"), value: details.email },
		{ label: __("Phone"), value: details.phone },
		{ label: __("Name on the account"), value: details.beneficiary_name },
		{
			label: __("Account number"),
			value: details.bank_account_last4 && `•••• ${details.bank_account_last4}`,
		},
		{ label: __("IFSC"), value: details.ifsc_code },
	].filter((row) => row.value)
})
</script>

<template>
	<ErrorMessage v-if="saved.error" :message="serverErrorMessage(saved.error)" />
	<div v-else-if="!saved.isFinished" class="space-y-3">
		<Skeleton v-for="row in 7" :key="row" class="h-5 w-full" />
	</div>
	<dl v-else-if="rows.length" class="space-y-3">
		<div
			v-for="row in rows"
			:key="row.label"
			class="grid grid-cols-[minmax(0,2fr)_minmax(0,3fr)] gap-4 text-base"
		>
			<dt class="text-ink-gray-5">{{ row.label }}</dt>
			<dd class="break-words tabular-nums text-ink-gray-8">{{ row.value }}</dd>
		</div>
	</dl>
	<p v-else class="text-p-base text-ink-gray-5">
		{{ __("{0} didn’t return your details.", [gateway]) }}
	</p>
</template>
