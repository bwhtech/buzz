<script setup lang="ts">
import { Button } from "frappe-ui"
import { computed } from "vue"

import PayoutReviewValue from "@/components/dashboard/payouts/PayoutReviewValue.vue"
import { type PayoutStep, useInjectedPayoutOnboarding } from "@/composables/usePayoutOnboarding"
import { payoutBusinessTypes, payoutCategories } from "@/utils/payoutChoices"
import { type PayoutFieldKey, payoutFields } from "@/utils/payoutForm"

const flow = useInjectedPayoutOnboarding()
const choices = [...payoutBusinessTypes(), ...payoutCategories()]

function shownValue(key: PayoutFieldKey) {
	const value = flow.state.form[key].trim()
	if (key === "phone") return value.replace("-", " ")
	if (key !== "type" && key !== "category") return value
	return choices.find((choice) => choice.value === value)?.label ?? value
}

const rowsOf = (step: PayoutStep) =>
	flow
		.asked(step)
		.filter((key) => key !== "confirm_account")
		.map((key) => ({
			key,
			label: payoutFields[key].label(flow.state.form),
			value: shownValue(key),
			masked: payoutFields[key].masked,
		}))
		.filter((row) => row.value)

const sections = computed(() =>
	flow.steps
		.map((step, index) => ({ step, index, rows: rowsOf(step) }))
		.filter((section) => section.rows.length),
)
</script>

<template>
	<div class="divide-y divide-outline-gray-1 rounded-5 border border-outline-gray-2">
		<section v-for="{ step, index, rows } in sections" :key="step.id" class="px-4 py-3">
			<div class="flex items-center justify-between">
				<h4 class="text-base font-medium text-ink-gray-8">{{ step.label }}</h4>
				<Button
					type="button"
					variant="ghost"
					:label="__('Edit')"
					:aria-label="__('Edit {0}', [step.label])"
					@click="flow.goTo(index)"
				/>
			</div>
			<dl class="mt-1 space-y-1.5">
				<div
					v-for="row in rows"
					:key="row.key"
					class="grid grid-cols-[minmax(0,2fr)_minmax(0,3fr)] gap-4 text-base"
				>
					<dt class="text-ink-gray-5">{{ row.label }}</dt>
					<dd class="text-ink-gray-8">
						<PayoutReviewValue :value="row.value" :masked="row.masked" />
					</dd>
				</div>
			</dl>
		</section>
	</div>
</template>
