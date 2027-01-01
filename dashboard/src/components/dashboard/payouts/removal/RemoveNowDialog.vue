<script setup lang="ts">
import { Button, Dialog, ErrorMessage } from "frappe-ui"
import { ref, watch } from "vue"

import { useRemoveNow } from "@/data/payouts"
import type { PayoutRemoval } from "@/types"
import { bankLabel } from "@/utils/payoutRemoval"
import { serverErrorMessage } from "@/utils/serverError"

// The one step that has no undo, so it says that and nothing else.
const props = defineProps<{ team: string; gateway: string; removal: PayoutRemoval }>()
const isOpen = defineModel<boolean>({ required: true })
const emit = defineEmits<{ changed: [] }>()

const removeNow = useRemoveNow()
const error = ref("")
watch(isOpen, () => (error.value = ""))

async function remove() {
	if (removeNow.loading) return
	error.value = ""
	await removeNow.submit({ team: props.team, gateway: props.gateway }).catch(() => null)
	error.value = serverErrorMessage(removeNow.error)
	// A refusal means something opened since the page loaded, so it is read again too.
	if (!removeNow.error) isOpen.value = false
	emit("changed")
}
</script>

<template>
	<Dialog
		v-model="isOpen"
		size="md"
		:title="__('Remove {0} now?', [bankLabel(removal.account)])"
		:dismissible="!removeNow.loading"
	>
		<p class="text-pretty text-p-base text-ink-gray-7">
			{{
				removal.next_account
					? __(
							"You can’t undo this. Registration stays closed until {0} approves your new account.",
							[gateway],
						)
					: __(
							"You can’t undo this. Registration stays closed until you set up payouts again and {0} approves your new account.",
							[gateway],
						)
			}}
		</p>
		<ErrorMessage class="mt-3" :message="error" />
		<div class="mt-6 flex justify-end gap-2">
			<Button :label="__('Not Now')" :disabled="removeNow.loading" @click="isOpen = false" />
			<Button
				variant="solid"
				theme="red"
				:label="__('Remove Now')"
				:loading="removeNow.loading"
				@click="remove"
			/>
		</div>
	</Dialog>
</template>
