<script setup lang="ts">
import { FormControl } from "frappe-ui"
import { computed, useId } from "vue"

import PayoutTypeCards from "@/components/dashboard/payouts/PayoutTypeCards.vue"
import PhoneInput from "@/components/PhoneInput.vue"
import { useInjectedPayoutOnboarding } from "@/composables/usePayoutOnboarding"
import { indianStates, payoutCategories } from "@/utils/payoutChoices"
import { cleanPayoutText, type PayoutFieldKey, payoutFields } from "@/utils/payoutForm"

const props = defineProps<{ field: PayoutFieldKey }>()
const flow = useInjectedPayoutOnboarding()
const id = useId()

const definition = computed(() => payoutFields[props.field])
const label = computed(() => definition.value.label(flow.state.form))
const placeholder = computed(() => definition.value.placeholder?.())
const error = computed(() => flow.visibleError(props.field))
const options = computed(() => {
	if (props.field === "category") return payoutCategories()
	return props.field === "state" ? indianStates : undefined
})
const branch = computed(() => (props.field === "ifsc" && !error.value ? flow.state.branch : null))
const help = computed(() => (branch.value ? "" : definition.value.help?.(flow.state.form)))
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
		<!-- The phone input labels itself: it has no id to point a label at. -->
		<div v-if="field !== 'phone'" class="flex items-center gap-1.5">
			<label :for="id" class="text-sm text-ink-gray-6">{{ label }}</label>
			<span v-if="definition.optional" class="text-sm text-ink-gray-4">{{ __("Optional") }}</span>
		</div>

		<PayoutTypeCards v-if="field === 'type'" v-model="model" :label="label" :error="error" />
		<FormControl
			v-else-if="options"
			:id="id"
			type="combobox"
			size="md"
			:options="options"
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
		<p
			v-else-if="field === 'postal_code' && flow.findingArea"
			class="text-sm text-ink-gray-5"
			role="status"
		>
			{{ __("Finding your city…") }}
		</p>
	</div>
</template>
