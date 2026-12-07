<script setup lang="ts">
import { Button, Dialog, Skeleton, Switch, toast } from "frappe-ui"
import { reactive, watch } from "vue"

import {
	EMAIL_KINDS,
	type NotificationPreferences,
	useNotificationPreferences,
	useUpdateNotificationPreferences,
} from "@/data/followers"

// The defaults every followed community inherits, unless it overrides them.
const isOpen = defineModel<boolean>({ required: true })
const emit = defineEmits<{ saved: [] }>()

const current = useNotificationPreferences()
const update = useUpdateNotificationPreferences()
const draft = reactive<Partial<NotificationPreferences>>({})

watch(
	isOpen,
	async (open) => {
		if (!open) return
		await current.submit().catch(() => null)
		if (current.data) Object.assign(draft, current.data)
	},
	{ immediate: true },
)

async function save() {
	await update.submit(draft).catch(() => null)
	if (update.error) return toast.error(update.error.message)
	toast.success(__("Email preferences saved"))
	emit("saved")
	isOpen.value = false
}
</script>

<template>
	<Dialog v-model="isOpen" :title="__('Community email preferences')">
		<Skeleton v-if="!current.data" class="h-56 rounded-6" />
		<div v-else class="space-y-4">
			<p class="text-p-base text-ink-gray-5">
				{{ __("Defaults for every community you follow. Each community can override them.") }}
			</p>
			<div class="rounded-6 border border-outline-gray-2 p-1">
				<Switch
					v-model="draft.mute_all_community_emails"
					padded
					:label="__('Mute all community emails')"
					:description="__('Stop every email from the communities you follow.')"
				/>
			</div>
			<div
				class="divide-y divide-outline-gray-1 rounded-6 border border-outline-gray-2 p-1"
				:class="{ 'opacity-50': draft.mute_all_community_emails }"
			>
				<Switch
					v-for="kind in EMAIL_KINDS"
					:key="kind.field"
					v-model="draft[kind.field]"
					padded
					:label="__(kind.label)"
					:description="__(kind.description)"
					:disabled="draft.mute_all_community_emails"
				/>
			</div>
		</div>

		<template #actions>
			<Button
				class="w-full"
				variant="solid"
				:label="__('Save')"
				:loading="update.loading"
				:disabled="!current.data"
				@click="save"
			/>
		</template>
	</Dialog>
</template>
