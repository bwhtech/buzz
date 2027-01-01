<script setup lang="ts">
import { Dialog } from "frappe-ui"
import { ref, watch } from "vue"

import type { PayoutAccount } from "@/types"
import { bankLabel } from "@/utils/payoutRemoval"

import RemoveForm from "./RemoveForm.vue"

defineProps<{ team: string; gateway: string; account: PayoutAccount }>()
const isOpen = defineModel<boolean>({ required: true })
const emit = defineEmits<{ scheduled: [] }>()

const busy = ref(false)
watch(isOpen, () => (busy.value = false))

function scheduled() {
	isOpen.value = false
	emit("scheduled")
}
</script>

<template>
	<Dialog
		v-model="isOpen"
		size="xl"
		:title="__('Remove {0}?', [bankLabel(account)])"
		:dismissible="!busy"
		:show-close-button="!busy"
	>
		<!-- Mounted with the dialog, so what removal stops is asked for only when it opens. -->
		<RemoveForm :team="team" :gateway="gateway" @scheduled="scheduled" @busy="busy = $event" />
	</Dialog>
</template>
