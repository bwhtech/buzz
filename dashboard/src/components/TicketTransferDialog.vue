<template>
	<Dialog v-model="isOpen">
		<template #title>
			<h3 class="text-2xl-semibold text-ink-gray-9">{{ __("Transfer Ticket") }}</h3>
		</template>
		<div class="space-y-4">
			<p class="text-ink-gray-7">
				{{
					__("The ticket moves to the new attendee right away. We'll email them and {0}.", [
						ticket?.attendee_name || ticket?.attendee_email || __("the current attendee"),
					])
				}}
			</p>

			<FormControl
				type="text"
				:label="__('First Name')"
				v-model="transferForm.first_name"
				:required="true"
			/>

			<FormControl type="text" :label="__('Last Name')" v-model="transferForm.last_name" />

			<FormControl
				type="email"
				:label="__('New Attendee Email')"
				v-model="transferForm.email"
				:required="true"
			/>
		</div>
		<template #actions="{ close }">
			<div class="flex gap-2">
				<Button
					variant="solid"
					@click="handleTransferTicket"
					:loading="transferResource.loading"
					:disabled="!transferForm.first_name || !transferForm.email"
				>
					{{ __("Transfer Ticket") }}
				</Button>
				<Button variant="outline" @click="close"> {{ __("Cancel") }} </Button>
			</div>
		</template>
	</Dialog>
</template>

<script setup lang="ts">
import { Button, Dialog, FormControl, toast, useCall } from "frappe-ui"
import { computed, ref, watch } from "vue"

import { serverErrorMessage } from "@/utils/serverError"

const props = defineProps({
	modelValue: {
		type: Boolean,
		default: false,
	},
	ticket: {
		type: Object,
		default: null,
	},
})

const emit = defineEmits(["update:modelValue", "success"])

const isOpen = computed({
	get: () => props.modelValue,
	set: (value) => emit("update:modelValue", value),
})

const transferForm = ref({
	first_name: "",
	last_name: "",
	email: "",
})

// Transfer ticket resource
const transferResource = useCall<unknown, Record<string, string>>({
	url: "/api/v2/method/buzz.api.tickets.transfer_ticket",
	method: "POST",
	immediate: false,
	onSuccess: () => {
		toast.success(__("Ticket transferred to {0}", [transferForm.value.email]))
		isOpen.value = false
		resetTransferForm()
		emit("success")
	},
	onError: (error) => {
		toast.error(`${__("Could not transfer the ticket")}: ${serverErrorMessage(error)}`)
	},
})

const handleTransferTicket = () => {
	if (!props.ticket || !transferForm.value.first_name || !transferForm.value.email) {
		toast.error(__("Please fill in all required fields"))
		return
	}

	transferResource.submit({
		ticket_id: props.ticket.name,
		new_first_name: transferForm.value.first_name,
		new_last_name: transferForm.value.last_name || "",
		new_email: transferForm.value.email,
	})
}

const resetTransferForm = () => {
	transferForm.value = {
		first_name: "",
		last_name: "",
		email: "",
	}
}

// Reset form when dialog is closed
watch(isOpen, (newValue) => {
	if (!newValue) {
		resetTransferForm()
	}
})
</script>
