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
		<!-- City and state join once the PIN code is in. The rest are there from the start. -->
		<TransitionGroup v-else tag="div" name="field" class="grid gap-x-3 gap-y-4 sm:grid-cols-2">
			<PayoutFieldRow v-for="key in flow.asked(step)" :key="key" :field="key" />
		</TransitionGroup>
		<p v-if="step.id === 'bank'" class="flex items-start gap-2 text-p-sm text-ink-gray-5">
			<span class="lucide-lock mt-0.5 size-3.5 shrink-0" aria-hidden="true" />
			{{
				__("We send your PAN and bank details to {0}. We don’t store them.", [
					flow.gateway?.name ?? "",
				])
			}}
		</p>
	</div>
</template>

<style scoped>
.field-enter-active {
	transition:
		opacity 200ms cubic-bezier(0.23, 1, 0.32, 1),
		transform 200ms cubic-bezier(0.23, 1, 0.32, 1);
}
.field-enter-from {
	opacity: 0;
	transform: translateY(4px);
}
@media (prefers-reduced-motion: reduce) {
	.field-enter-from {
		transform: none;
	}
}
</style>
