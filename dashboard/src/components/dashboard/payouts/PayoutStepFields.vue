<script setup lang="ts">
import { onMounted } from "vue"

import PayoutConsent from "@/components/dashboard/payouts/PayoutConsent.vue"
import PayoutFieldRow from "@/components/dashboard/payouts/PayoutFieldRow.vue"
import PayoutReview from "@/components/dashboard/payouts/PayoutReview.vue"
import { type PayoutStep, useInjectedPayoutOnboarding } from "@/composables/usePayoutOnboarding"

defineProps<{ step: PayoutStep }>()
const emit = defineEmits<{ ready: [] }>()
const flow = useInjectedPayoutOnboarding()

// Waits a frame so the dialog has placed its own focus first.
onMounted(() => requestAnimationFrame(() => emit("ready")))
</script>

<template>
	<div class="space-y-5" data-step>
		<template v-if="step.id === 'review'">
			<PayoutReview />
			<PayoutConsent />
		</template>
		<div v-else class="grid gap-x-3 gap-y-4 sm:grid-cols-2">
			<PayoutFieldRow v-for="key in flow.asked(step)" :key="key" :field="key" />
		</div>
		<p v-if="step.id === 'bank'" class="flex items-start gap-2 text-p-sm text-ink-gray-5">
			<span class="lucide-lock mt-0.5 size-3.5 shrink-0" aria-hidden="true" />
			{{
				__(
					"We send your PAN and bank details to {0}. We only store your bank’s name and the last four digits.",
					[flow.gateway?.name ?? ""],
				)
			}}
		</p>
	</div>
</template>
