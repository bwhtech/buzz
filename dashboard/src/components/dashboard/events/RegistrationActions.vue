<script setup lang="ts">
import { ref } from "vue"

import GuestRegistrationDialog from "@/components/dashboard/events/GuestRegistrationDialog.vue"
import QuickActionsRail from "@/components/dashboard/events/QuickActionsRail.vue"
import QuickActionTile from "@/components/dashboard/events/QuickActionTile.vue"
import SubmissionStateDialog from "@/components/dashboard/events/SubmissionStateDialog.vue"

const props = defineProps<{
	event: string
	closed: boolean
	canWrite: boolean
	registrationForm?: string | null
	allowGuestBooking: boolean
	guestVerificationMethod: string
}>()
const emit = defineEmits<{ changed: [] }>()

const dialogOpen = ref(false)
const guestDialogOpen = ref(false)
</script>

<template>
	<QuickActionsRail
		subject="Registration"
		open-icon="lucide-ticket"
		closed-icon="lucide-ticket-x"
		:closed="closed"
		:can-write="canWrite"
		:form="canWrite ? registrationForm : null"
		@toggle="dialogOpen = true"
	>
		<QuickActionTile
			icon="lucide-scan-face"
			title="Login Required"
			:subtitle="allowGuestBooking ? 'Disabled' : 'Enabled'"
			:tone="allowGuestBooking ? 'gray' : 'violet'"
			:disabled="!canWrite"
			@click="guestDialogOpen = true"
		/>
	</QuickActionsRail>

	<SubmissionStateDialog
		v-model="dialogOpen"
		kind="registrations"
		:event="event"
		:closed="closed"
		@changed="emit('changed')"
	/>

	<GuestRegistrationDialog
		v-model="guestDialogOpen"
		:event="event"
		:enabled="allowGuestBooking"
		:method="guestVerificationMethod"
		@changed="emit('changed')"
	/>
</template>
