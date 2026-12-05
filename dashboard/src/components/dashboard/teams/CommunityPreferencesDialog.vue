<script setup lang="ts">
import { Button, Dialog, Select, Switch } from "frappe-ui"
import { reactive, ref, watch } from "vue"

import {
	EMAIL_KINDS,
	type FollowPreferences,
	type FollowStatus,
	useFollowActions,
	useNotificationPreferences,
} from "@/data/followers"

// One followed community's emails: mute it, override each kind of email, or unfollow.
const props = defineProps<{
	team: string
	teamName: string
	isMuted: boolean
	preferences: FollowPreferences | null
}>()
const isOpen = defineModel<boolean>({ required: true })
const emit = defineEmits<{ saved: [status: FollowStatus] }>()

const globals = useNotificationPreferences()
const { run } = useFollowActions()
const saving = ref<"save" | "unfollow" | null>(null)

const draft = reactive({
	is_muted: false,
	notify_announcements: "",
	notify_new_events: "",
	notify_event_reminders: "",
	notify_event_digests: "",
} as FollowPreferences & { is_muted: boolean })

watch(
	isOpen,
	(open) => {
		if (!open) return
		Object.assign(draft, {
			is_muted: props.isMuted,
			notify_announcements: "",
			notify_new_events: "",
			notify_event_reminders: "",
			notify_event_digests: "",
			...props.preferences,
		})
		globals.submit().catch(() => null)
	},
	{ immediate: true },
)

function options(globalOn: boolean | undefined) {
	const fallback = globalOn === undefined ? "" : globalOn ? __("On") : __("Off")
	return [
		{ value: "", label: fallback ? __("Default ({0})", [fallback]) : __("Default") },
		{ value: "Enabled", label: __("On") },
		{ value: "Disabled", label: __("Off") },
	]
}

async function act(action: "save" | "unfollow") {
	saving.value = action
	const status =
		action === "save"
			? await run("update_community_preferences", { team: props.team, ...draft })
			: await run("unfollow", { team: props.team })
	saving.value = null
	if (!status) return
	emit("saved", status)
	isOpen.value = false
}
</script>

<template>
	<Dialog v-model="isOpen" :title="__('Emails from {0}', [teamName])">
		<div class="space-y-4">
			<div class="rounded-6 border border-outline-gray-2 p-1">
				<Switch
					v-model="draft.is_muted"
					padded
					:label="__('Mute this community')"
					:description="__('Keep following, but get no emails from it.')"
				/>
			</div>
			<p v-if="globals.data?.mute_all_community_emails" class="text-p-sm text-ink-gray-5">
				{{ __("All community emails are muted in your email preferences.") }}
			</p>
			<div class="space-y-3" :class="{ 'opacity-50': draft.is_muted }">
				<div
					v-for="kind in EMAIL_KINDS"
					:key="kind.field"
					class="flex items-center justify-between gap-4"
				>
					<div class="min-w-0">
						<p class="text-base font-medium text-ink-gray-8">{{ __(kind.label) }}</p>
						<p class="text-p-sm text-ink-gray-5">{{ __(kind.description) }}</p>
					</div>
					<Select
						v-model="draft[kind.field]"
						class="w-36 shrink-0"
						:aria-label="__(kind.label)"
						:disabled="draft.is_muted"
						:options="options(globals.data?.[kind.field])"
					/>
				</div>
			</div>
		</div>

		<template #actions>
			<div class="flex flex-wrap justify-between gap-2">
				<Button
					variant="ghost"
					theme="red"
					:label="__('Unfollow')"
					:loading="saving === 'unfollow'"
					@click="act('unfollow')"
				/>
				<Button
					variant="solid"
					:label="__('Save')"
					:loading="saving === 'save'"
					@click="act('save')"
				/>
			</div>
		</template>
	</Dialog>
</template>
