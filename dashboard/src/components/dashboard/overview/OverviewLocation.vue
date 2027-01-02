<script setup lang="ts">
import { Dialog, type DialogAction, ErrorMessage, toast } from "frappe-ui"
import { computed, ref } from "vue"

import LocationDialog from "@/components/dashboard/events/location/LocationDialog.vue"

import type { SaveEvent } from "./overviewData"

// Picks the event's venue and saves it. There is no Save step after the pick, so when the
// change emails guests it asks first.
const props = defineProps<{
	team: string
	venue: string
	save: SaveEvent
	emailsGuests: boolean
}>()
const isPicking = defineModel<boolean>({ required: true })

const picked = ref("")
const isConfirming = ref(false)
const error = ref("")

async function pick(venue: string) {
	if (venue === props.venue) return
	if (props.emailsGuests) {
		picked.value = venue
		error.value = ""
		isConfirming.value = true
		return
	}
	const failure = await props.save({ venue })
	if (failure) toast.error(failure)
}

async function confirm() {
	error.value = await props.save({ venue: picked.value })
	if (!error.value) isConfirming.value = false
}

const verb = computed(() => (props.venue ? "Change location" : "Add location"))
const actions = computed<DialogAction[]>(() => [
	{ label: "Cancel" },
	{ label: verb.value, variant: "solid", onClick: confirm },
])
</script>

<template>
	<LocationDialog
		v-model="isPicking"
		:team="team"
		:venue="venue"
		:title="verb"
		:show-zoom="false"
		@picked="pick"
	/>
	<Dialog
		v-model="isConfirming"
		size="sm"
		:title="`${verb}?`"
		message="Everyone with a ticket gets an email about the new location."
		:actions="actions"
	>
		<ErrorMessage v-if="error" :message="error" />
	</Dialog>
</template>
