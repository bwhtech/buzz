<script setup lang="ts">
import { Select, dayjsLocal } from "frappe-ui"
import { computed } from "vue"

import { type Condition, ListFilters } from "@/components/common/filters"
import MessageComposerDrawer from "@/components/dashboard/communications/MessageComposerDrawer.vue"
import { useRecipientCount } from "@/data/communications"
import type { CommunicationDraft, CommunicationItem, EventCommunications } from "@/types"
import { audienceOptions, describeCondition } from "@/utils/communicationText"

const props = defineProps<{
	event: string
	filterFields: EventCommunications["filter_fields"] | null
	// A sent message to read back; null means the drawer is composing.
	viewing: CommunicationItem | null
	canWrite: boolean
	sending: boolean
}>()
const open = defineModel<boolean>("open", { required: true })
const draft = defineModel<CommunicationDraft>("draft", { required: true })
const emit = defineEmits<{ send: [] }>()

const count = useRecipientCount(() => ({
	event: props.event,
	audience: draft.value.audience,
	filters: JSON.stringify(draft.value.conditions),
}))

const viewedFilters = computed(() => {
	const row = props.viewing
	if (!row) return ""
	const fields = props.filterFields?.[row.audience] ?? []
	const conditions: Condition[] = row.filters ? JSON.parse(row.filters) : []
	const described = conditions.map((condition) => describeCondition(condition, fields))
	// "Speakers · Status is Rejected": the audience leads, since a condition alone does not say who.
	return [row.audience, ...described.filter(Boolean)].join(" · ")
})
const viewedByline = computed(() => {
	if (!props.viewing) return ""
	const when = dayjsLocal(props.viewing.scheduled_at || props.viewing.creation).format(
		"D MMM YYYY, h:mm A",
	)
	return `${props.viewing.sent_by} · ${when}`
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
		compose-description="Choose who receives it, then write it."
		subject-placeholder="Defaults to the event title"
		:can-write="canWrite"
		:sending="sending"
		@send="emit('send')"
	>
		<template #view-meta>
			<div v-if="viewing" class="grid grid-cols-2 gap-x-5 gap-y-3">
				<div class="space-y-0.5">
					<p class="text-base text-ink-gray-5">Recipients</p>
					<p class="text-base text-ink-gray-8">{{ viewedFilters }}</p>
				</div>
				<div class="space-y-0.5">
					<p class="text-base text-ink-gray-5">Reached</p>
					<p class="text-base text-ink-gray-8">{{ viewing.recipient_count }} people</p>
				</div>
			</div>
		</template>

		<template #compose-audience>
			<ListFilters
				v-model="draft.conditions"
				:fields="canWrite ? (filterFields?.[draft.audience] ?? []) : []"
				disable-shortcut
				label-filter
			>
				<Select
					v-model="draft.audience"
					class="flex-1"
					label="Recipients"
					:options="audienceOptions"
					:disabled="!canWrite"
				/>
			</ListFilters>
			<!-- The last count stays put and dims while the next one is fetched: swapping the
			     text for "Counting…" on every keystroke made the line jump. -->
			<p
				aria-live="polite"
				class="reach text-sm text-ink-gray-5"
				:class="count.loading && 'opacity-50'"
			>
				<template v-if="count.data">Reaches {{ count.data.count }} people</template>
				<template v-else>Counting…</template>
			</p>
		</template>
	</MessageComposerDrawer>
</template>
