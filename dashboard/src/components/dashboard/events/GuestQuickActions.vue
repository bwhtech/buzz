<script setup lang="ts">
import { Button, toast } from "frappe-ui"
import { computed, ref } from "vue"

import QuickActionTile, { PRESSABLE } from "@/components/dashboard/events/QuickActionTile.vue"
import FormEditCard from "@/components/dashboard/form-builder/FormEditCard.vue"
import type { EventGuest, EventGuests } from "@/types"
import { downloadCsv } from "@/utils/csv"
import { fetchAllPages } from "@/utils/fetchAllPages"

const props = defineProps<{
	event: string
	title?: string | null
	// What the list is currently showing, so the export is the same list.
	query: { search: string; filters: string; order: string }
	registrationForm?: string | null
	canInvite: boolean
}>()
const emit = defineEmits<{ invite: [] }>()

const exporting = ref(false)

const fetchAll = () =>
	fetchAllPages<EventGuest, EventGuests>(
		"buzz.api.events.get_event_guests",
		{ event: props.event, ...props.query },
		(page) => page.guests,
	)

async function exportGuests() {
	exporting.value = true
	try {
		const guests = await fetchAll()
		// A column per question anyone answered; a guest who skipped it gets a blank cell.
		const questions = [
			...new Set(guests.flatMap((guest) => guest.answers.map((answer) => answer.label))),
		]
		downloadCsv(`${props.title || "guests"}.csv`, [
			["Name", "Email", "Ticket type", "Registered at", ...questions],
			...guests.map((guest) => {
				const answers = Object.fromEntries(
					guest.answers.map((answer) => [answer.label, answer.value]),
				)
				return [
					guest.attendee_name,
					guest.attendee_email,
					guest.ticket_type,
					guest.registered_at,
					...questions.map((question) => answers[question]),
				]
			}),
		])
	} catch {
		toast.error("Could not export the guest list. Try again.")
	} finally {
		exporting.value = false
	}
}

const actions = computed(() => [
	{ label: "Download CSV", icon: "lucide-download", run: exportGuests, loading: exporting.value },
])
</script>

<template>
	<h3 class="text-p-sm font-medium text-ink-gray-5">Quick actions</h3>
	<QuickActionTile
		v-if="canInvite"
		icon="lucide-user-plus"
		title="Invite guests"
		subtitle="Free tickets, sent by email"
		tone="violet"
		@click="emit('invite')"
	/>
	<FormEditCard v-if="registrationForm" :form="registrationForm" />
	<section class="space-y-1 pt-1">
		<Button
			v-for="action in actions"
			:key="action.label"
			:class="`w-full !justify-start ${PRESSABLE}`"
			variant="ghost"
			:label="action.label"
			:loading="action.loading"
			@click="action.run"
		>
			<template #prefix>
				<span class="size-4" :class="action.icon" aria-hidden="true" />
			</template>
		</Button>
	</section>
</template>
