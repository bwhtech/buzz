<script setup lang="ts">
import { Button } from "frappe-ui"

import PayoutRoute from "@/components/dashboard/payouts/PayoutRoute.vue"
import type { PayoutAccount } from "@/types"

// The next account under review after a removal: paid tickets wait for approval.
defineProps<{ account: PayoutAccount; checking: boolean; closedEvents: boolean }>()
defineEmits<{ check: [] }>()
</script>

<template>
	<div class="overflow-hidden rounded-5 border border-outline-gray-2">
		<div class="grid place-items-center border-b border-outline-gray-1 bg-surface-gray-1 py-8">
			<PayoutRoute
				status="Pending"
				:gateway="account.gateway"
				:fixes="[]"
				:bank="account.bank_name"
				:last-four="account.bank_account_last4"
			/>
		</div>
		<div class="flex flex-wrap items-center gap-x-6 gap-y-4 p-4">
			<div class="min-w-56 flex-1" role="status">
				<p class="text-base font-medium text-ink-gray-9">
					{{ __("{0} is checking your details", [account.gateway]) }}
				</p>
				<p class="mt-1 text-pretty text-p-sm text-ink-gray-5">
					{{
						closedEvents
							? __("Registration reopens once your account is approved.")
							: __("You can sell paid tickets once your account is approved.")
					}}
				</p>
				<!-- The route is a drawing, so its number is also here for screen readers. -->
				<p v-if="account.bank_account_last4" class="sr-only">
					{{ __("Bank account ending in {0}", [account.bank_account_last4]) }}
				</p>
			</div>
			<Button
				variant="ghost"
				:label="__('Check Now')"
				:loading="checking"
				@click="$emit('check')"
			/>
		</div>
	</div>
</template>
