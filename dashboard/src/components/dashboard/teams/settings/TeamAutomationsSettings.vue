<script setup lang="ts">
import { Button, ErrorMessage, FormControl, Select, Skeleton, Switch, toast } from "frappe-ui"
import { computed, reactive, watch } from "vue"

import {
	type AutomationSettings,
	useCommunityCommunications,
	useUpdateAutomationSettings,
} from "@/data/communityCommunications"
import { serverErrorMessage } from "@/utils/serverError"

const props = defineProps<{ team: string }>()

const page = useCommunityCommunications(props.team)
const updateSettings = useUpdateAutomationSettings()

type Form = AutomationSettings & { support_email: string }
const form = reactive({} as Form)

const saved = computed<Form | null>(() =>
	page.data ? { ...page.data.automations, support_email: page.data.support_email || "" } : null,
)
const reset = () => saved.value && Object.assign(form, saved.value)
watch(saved, reset, { immediate: true })

const canEdit = computed(() => Boolean(page.data?.can_edit_settings))
const isDirty = computed(
	() =>
		Boolean(saved.value) &&
		(Object.keys(saved.value!) as (keyof Form)[]).some(
			(key) => String(form[key]) !== String(saved.value![key]),
		),
)

const reminderOptions = [
	{ label: "Off", value: "0" },
	{ label: "1 day before", value: "1" },
	{ label: "2 days before", value: "2" },
	{ label: "3 days before", value: "3" },
	{ label: "1 week before", value: "7" },
]
// Select works in strings; the setting is a number of days.
const reminderDays = computed({
	get: () => String(form.auto_remind_before_days),
	set: (value: string) => (form.auto_remind_before_days = Number(value)),
})
const digestOptions = ["Off", "Weekly", "Monthly"]

async function save() {
	try {
		await updateSettings.submit({
			team: props.team,
			...form,
			support_email: form.support_email.trim(),
		})
		await page.reload()
		toast.success("Email settings saved")
	} catch (error) {
		toast.error(serverErrorMessage(error) || "Could not save. Try again.")
	}
}
</script>

<template>
	<section class="space-y-4">
		<h2 class="text-xl font-semibold text-ink-gray-8">Follower emails</h2>

		<ErrorMessage v-if="page.error" :message="serverErrorMessage(page.error)" />
		<Skeleton v-else-if="!page.data" class="h-64 w-full rounded-6" />

		<form v-else class="space-y-4" @submit.prevent="save">
			<p v-if="!canEdit" class="text-p-sm text-ink-gray-5">
				Only a team owner or admin can change these.
			</p>

			<div class="divide-y divide-outline-gray-1 rounded-6 border border-outline-gray-2 p-1">
				<Switch
					v-model="form.auto_notify_new_event"
					padded
					label="New events"
					description="Email followers when the team publishes an event. Each email waits 5 minutes, so you can cancel it from Announcements."
					:disabled="!canEdit"
				/>
				<Switch
					v-model="form.auto_notify_approved_events"
					padded
					label="Approved submissions"
					description="Email followers when you approve an event another team submitted to your community."
					:disabled="!canEdit"
				/>
			</div>

			<div class="grid gap-4 sm:grid-cols-2">
				<Select
					v-model="reminderDays"
					label="Event reminders"
					:options="reminderOptions"
					:disabled="!canEdit"
				/>
				<Select
					v-model="form.event_digest_frequency"
					label="Upcoming events digest"
					:options="digestOptions"
					:disabled="!canEdit"
				/>
			</div>
			<p class="-mt-2 text-p-sm text-ink-gray-5">
				Reminders go only to followers who have not registered yet. The digest lists the community's
				upcoming events.
			</p>

			<FormControl
				v-model="form.support_email"
				type="email"
				label="Reply-to email"
				placeholder="hello@yourteam.com"
				description="Replies to every follower email go here. Leave it empty and replies go to whoever sent it."
				:disabled="!canEdit"
			/>

			<Switch
				:model-value="form.show_support_email && !!form.support_email.trim()"
				label="Show this email on event pages"
				:description="
					form.support_email.trim()
						? 'Adds a “Questions? Email us” link to your event pages. Anyone visiting can get this address.'
						: 'Add an email address above to use this.'
				"
				:disabled="!canEdit || !form.support_email.trim()"
				@update:model-value="form.show_support_email = $event"
			/>

			<div v-if="canEdit" class="flex gap-2">
				<Button
					type="submit"
					variant="solid"
					label="Save"
					:disabled="!isDirty"
					:loading="updateSettings.loading"
				/>
				<Button v-if="isDirty" label="Discard" @click="reset" />
			</div>
		</form>
	</section>
</template>
