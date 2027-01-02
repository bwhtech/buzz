<script setup lang="ts">
import { FormControl } from "frappe-ui"
import { computed, inject, useId } from "vue"

import PayoutChoiceCards from "@/components/dashboard/payouts/PayoutChoiceCards.vue"
import PhoneInput from "@/components/PhoneInput.vue"
import { payoutEmailHintKey, useInjectedPayoutOnboarding } from "@/composables/usePayoutOnboarding"
import { indianStates, payoutBusinessTypes, payoutCategories } from "@/utils/payoutChoices"
import { cleanPayoutText, type PayoutFieldKey, payoutFields } from "@/utils/payoutForm"

const props = defineProps<{ field: PayoutFieldKey }>()
const flow = useInjectedPayoutOnboarding()
const emailHint = inject(payoutEmailHintKey, () => undefined)
const id = useId()

const definition = computed(() => payoutFields[props.field])
const label = computed(() => definition.value.label(flow.state.form))
const placeholder = computed(() => definition.value.placeholder?.())
const error = computed(() => flow.visibleError(props.field))
const cards = computed(() => {
	if (props.field === "type") return payoutBusinessTypes()
	return props.field === "category" ? payoutCategories() : undefined
})
const branch = computed(() => (props.field === "ifsc" && !error.value ? flow.state.branch : null))
const help = computed(() => {
	if (branch.value) return ""
	const hint = props.field === "email" ? emailHint() : undefined
	return hint ?? definition.value.help?.(flow.state.form)
})
const inputMode = computed(() => {
	if (props.field === "email") return "email"
	return definition.value.accepts === "digits" ? "numeric" : undefined
})

const model = computed({
	get: () => flow.state.form[props.field],
	set: (raw: unknown) => flow.set(props.field, String(raw ?? "")),
})

// Rewrites the box before the control reads it, so a refused character never shows.
function filterTyping(event: Event) {
	const input = event.target
	if (!definition.value.accepts || !(input instanceof HTMLInputElement)) return
	const text = cleanPayoutText(props.field, input.value)
	if (text === input.value) return
	const typed = input.value.slice(0, input.selectionStart ?? undefined)
	const caret = cleanPayoutText(props.field, typed).length
	input.value = text
	input.setSelectionRange(caret, caret)
}

function markLeft() {
	if (model.value) flow.state.left[props.field] = true
}
</script>

<template>
	<div
		class="space-y-1.5"
		:class="!definition.half && 'sm:col-span-2'"
		:data-invalid="error ? true : undefined"
		@focusout="markLeft"
		@input.capture="filterTyping"
	>
		<!-- The phone input labels itself, and the step title already names the cards. -->
		<div v-if="field !== 'phone' && !cards" class="flex items-center gap-1.5">
			<label :for="id" class="text-sm text-ink-gray-6">{{ label }}</label>
			<span v-if="definition.optional" class="text-sm text-ink-gray-4">{{ __("Optional") }}</span>
		</div>

		<PayoutChoiceCards
			v-if="cards"
			v-model="model"
			:choices="cards"
			:label="label"
			:error="error"
			@pick="flow.next"
		/>
		<FormControl
			v-else-if="field === 'state'"
			:id="id"
			type="combobox"
			size="md"
			:options="indianStates"
			:model-value="model || null"
			:placeholder="placeholder"
			:error="error || undefined"
			@update:model-value="model = $event"
		/>
		<PhoneInput
			v-else-if="field === 'phone'"
			v-model="model"
			size="md"
			:label="label"
			:error="error"
		/>
		<FormControl
			v-else
			:id="id"
			v-model="model"
			type="text"
			size="md"
			:placeholder="placeholder"
			:inputmode="inputMode"
			:description="help || undefined"
			:error="error || undefined"
			autocomplete="off"
			spellcheck="false"
		/>
		<p v-if="branch" class="flex items-center gap-1.5 text-sm text-ink-gray-6" role="status">
			<span class="lucide-circle-check size-3.5 shrink-0 text-ink-green-6" aria-hidden="true" />
			<span class="truncate">{{ [branch.bank, branch.branch].filter(Boolean).join(", ") }}</span>
		</p>
	</div>
</template>
