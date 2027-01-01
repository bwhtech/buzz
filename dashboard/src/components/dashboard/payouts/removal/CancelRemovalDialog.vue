<script setup lang="ts">
import { Button, Dialog, ErrorMessage } from "frappe-ui"

import type { PayoutRemoval } from "@/types"
import { bankLabel } from "@/utils/payoutRemoval"

// Asked only when cancelling also throws away a new account.
defineProps<{ removal: PayoutRemoval; cancelling: boolean; error: string }>()
const isOpen = defineModel<boolean>({ required: true })
defineEmits<{ confirm: [] }>()
</script>

<template>
	<Dialog v-model="isOpen" size="md" :title="__('Cancel the removal?')" :dismissible="!cancelling">
		<p class="text-pretty text-p-base text-ink-gray-7">
			{{ __("We’ll keep {0} and drop the new account you added.", [bankLabel(removal.account)]) }}
		</p>
		<ErrorMessage class="mt-3" :message="error" />
		<div class="mt-6 flex justify-end gap-2">
			<Button :label="__('Not Now')" :disabled="cancelling" @click="isOpen = false" />
			<Button
				variant="solid"
				:label="__('Cancel Removal')"
				:loading="cancelling"
				@click="$emit('confirm')"
			/>
		</div>
	</Dialog>
</template>
