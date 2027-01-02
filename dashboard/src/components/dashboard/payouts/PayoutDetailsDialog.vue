<script setup lang="ts">
import { Button, Dialog } from "frappe-ui"

import PayoutDetailsList from "@/components/dashboard/payouts/PayoutDetailsList.vue"

defineProps<{ team: string; gateway: string }>()
const isOpen = defineModel<boolean>({ required: true })
const emit = defineEmits<{ change: [] }>()

function change() {
	isOpen.value = false
	emit("change")
}
</script>

<template>
	<Dialog v-model="isOpen" size="md" :title="__('Your payout details')">
		<!-- Mounted with the dialog, so the details are asked for only when it opens. -->
		<PayoutDetailsList :team="team" :gateway="gateway" />
		<p class="mt-5 flex items-start gap-2 text-p-sm text-ink-gray-5">
			<span class="lucide-lock mt-0.5 size-3.5 shrink-0" aria-hidden="true" />
			{{
				__("{0} keeps these details. We only store your bank’s name and the last four digits.", [
					gateway,
				])
			}}
		</p>
		<div class="mt-5 flex justify-end gap-2">
			<Button :label="__('Change Details')" @click="change" />
			<Button variant="solid" :label="__('Done')" @click="isOpen = false" />
		</div>
	</Dialog>
</template>
