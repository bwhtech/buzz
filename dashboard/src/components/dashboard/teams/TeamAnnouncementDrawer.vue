<script setup lang="ts">
import { Button, Checkbox, Select, dayjsLocal } from "frappe-ui"
import { computed } from "vue"

import MessageComposerDrawer from "@/components/dashboard/communications/MessageComposerDrawer.vue"
import type { CommunityCommunicationItem } from "@/data/communityCommunications"
import { followerCountLabel } from "@/data/followers"

export type TeamDraft = {
	subject: string
	message: string
	scheduled_at: string
	event: string
	exclude_registered: boolean
}

const props = defineProps<{
	// A sent message to read back; null means the drawer is composing.
	viewing: CommunityCommunicationItem | null
	eventOptions: { label: string; value: string }[]
	reach: number
	counting: boolean
	canWrite: boolean
	sending: boolean
	cancelling: boolean
}>()
const open = defineModel<boolean>("open", { required: true })
const draft = defineModel<TeamDraft>("draft", { required: true })
const emit = defineEmits<{ send: []; cancel: [row: CommunityCommunicationItem] }>()

const viewedByline = computed(() => {
	const row = props.viewing
	if (!row) return ""
	const when = dayjsLocal(row.sent_at || row.scheduled_at || row.creation).format(
		"D MMM YYYY, h:mm A",
	)
	return `${row.sent_by} · ${when}`
})
</script>

<template>
	<MessageComposerDrawer
		v-model:open="open"
		v-model:subject="draft.subject"
		v-model:message="draft.message"
		v-model:scheduled-at="draft.scheduled_at"
		:viewing="viewing"
		:viewed-byline="viewedByline"
		compose-description="Write an announcement to your followers."
		subject-placeholder="Defaults to the community name"
		:can-write="canWrite"
		:sending="sending"
		:can-compose-extra="reach > 0"
		:has-view-footer="Boolean(viewing && canWrite && viewing.status === 'Scheduled')"
		@send="emit('send')"
	>
		<template #view-meta>
			<div v-if="viewing" class="grid grid-cols-2 gap-x-5 gap-y-3 text-base">
				<div class="space-y-0.5">
					<p class="text-ink-gray-5">Status</p>
					<p class="text-ink-gray-8">{{ viewing.status }}</p>
				</div>
				<div class="space-y-0.5">
					<p class="text-ink-gray-5">Reached</p>
					<p class="text-ink-gray-8">
						{{ viewing.status === "Sent" ? followerCountLabel(viewing.recipient_count) : "—" }}
					</p>
				</div>
				<div class="space-y-0.5">
					<p class="text-ink-gray-5">Trigger</p>
					<p class="text-ink-gray-8">{{ viewing.trigger_type }}</p>
				</div>
				<div v-if="viewing.event" class="space-y-0.5">
					<p class="text-ink-gray-5">Event</p>
					<p class="text-ink-gray-8">
						{{ viewing.event
						}}<template v-if="viewing.exclude_registered"> · registered guests skipped</template>
					</p>
				</div>
			</div>
		</template>

		<template #compose-audience>
			<Select
				v-model="draft.event"
				label="About an event (optional)"
				:options="eventOptions"
				:disabled="!canWrite"
			/>
			<Checkbox
				v-if="draft.event"
				v-model="draft.exclude_registered"
				label="Skip followers already registered for this event"
			/>
			<!-- The last count stays put and dims while the next one is fetched. -->
			<p aria-live="polite" class="reach text-sm text-ink-gray-5" :class="counting && 'opacity-50'">
				Reaches {{ followerCountLabel(reach) }}
			</p>
		</template>

		<template #view-footer>
			<Button
				v-if="viewing"
				label="Cancel send"
				:loading="cancelling"
				@click="emit('cancel', viewing)"
			/>
		</template>
	</MessageComposerDrawer>
</template>
