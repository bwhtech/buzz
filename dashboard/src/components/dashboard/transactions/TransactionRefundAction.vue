<script setup lang="ts">
import { Button, dayjsLocal } from "frappe-ui"
import { computed, ref } from "vue"

import RefundDialog from "@/components/dashboard/transactions/RefundDialog.vue"
import TransactionSection from "@/components/dashboard/transactions/TransactionSection.vue"
import type { TransactionDetail, TransactionRefunding } from "@/types"

const props = defineProps<{
	event: string
	transaction: TransactionDetail
	refunding: TransactionRefunding
}>()

const emit = defineEmits<{ changed: [] }>()

const open = ref(false)
// The request section already says a refund is on its way, and there is nothing to answer.
const hidden = computed(
	() => props.refunding.can_refund && props.refunding.cancellation_request?.refund_in_progress,
)
const refundBy = computed(() =>
	props.refunding.refund_by ? dayjsLocal(props.refunding.refund_by).format("D MMM YYYY") : "",
)
</script>

<template>
	<TransactionSection v-if="!hidden" title="Refund">
		<p v-if="!refunding.can_refund" class="text-p-base text-ink-gray-6">{{ refunding.reason }}</p>
		<p v-else-if="refunding.cancellation_request" class="text-p-base text-ink-gray-6">
			Answer the cancellation request first.
		</p>
		<template v-else>
			<p v-if="refundBy" class="text-p-base text-ink-gray-6">
				Refund by {{ refundBy }}. After that the money goes to your bank account and you refund the
				buyer yourself.
			</p>
			<Button icon-left="lucide-undo-2" label="Refund buyer" @click="open = true" />
		</template>

		<RefundDialog
			v-model="open"
			:event="event"
			:transaction="transaction"
			:refunding="refunding"
			@changed="emit('changed')"
		/>
	</TransactionSection>
</template>
