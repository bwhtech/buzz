<script setup lang="ts">
import { Button, Checkbox, DateTimePicker, FormControl, Select, dayjsLocal } from "frappe-ui"
import { Editor, EditorContent, EditorFixedMenu } from "frappe-ui/editor"
import { computed, ref, watch } from "vue"

import {
	Drawer,
	DrawerCloseButton,
	DrawerContent,
	DrawerDescription,
	DrawerTitle,
} from "@/components/common/drawer"
import type { CommunityCommunicationItem } from "@/data/communityCommunications"
import { followerCountLabel } from "@/data/followers"
import { hasText } from "@/utils/communicationText"
import { richTextExtensions, richTextToolbar } from "@/utils/richTextEditor"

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

// Scheduling is a mode of the footer rather than a field: most messages go out now, so
// the picker only appears once asked for, and clearing it sends now again.
const scheduling = ref(false)
watch(open, (isOpen) => isOpen && (scheduling.value = !!draft.value.scheduled_at))
const minSchedule = dayjsLocal().format("YYYY-MM-DD HH:mm:ss")

const canSend = computed(
	() =>
		props.canWrite &&
		hasText(draft.value.message) &&
		props.reach > 0 &&
		!props.sending &&
		(!scheduling.value || !!draft.value.scheduled_at),
)

function send() {
	if (!scheduling.value) draft.value.scheduled_at = ""
	emit("send")
}

const viewedWhen = computed(() => {
	const row = props.viewing
	if (!row) return ""
	return dayjsLocal(row.sent_at || row.scheduled_at || row.creation).format("D MMM YYYY, h:mm A")
})
</script>

<template>
	<Drawer v-model:open="open" swipe-direction="right">
		<DrawerContent size="lg" :close-on-outside-click="!!viewing">
			<div class="flex items-center gap-2 p-4 pb-0">
				<DrawerCloseButton />
			</div>

			<!-- Reading a sent message -->
			<div
				v-if="viewing"
				class="flex flex-1 flex-col space-y-4 overflow-y-auto overscroll-contain p-4"
			>
				<DrawerTitle class="text-2xl font-semibold text-pretty text-ink-gray-9">
					{{ viewing.subject || "No subject" }}
				</DrawerTitle>
				<DrawerDescription class="text-base text-ink-gray-5">
					{{ viewing.sent_by }} · {{ viewedWhen }}
				</DrawerDescription>

				<div class="grid grid-cols-2 gap-x-5 gap-y-3 text-base">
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

				<!-- The same editor, read-only, rather than v-html: only what the composer can produce is rendered. -->
				<Editor :model-value="viewing.message" :extensions="richTextExtensions" :editable="false">
					<EditorContent
						class="prose prose-sm max-w-none text-base leading-[1.6] text-ink-gray-7"
					/>
				</Editor>
			</div>

			<!-- Composing -->
			<div v-else class="flex flex-1 flex-col space-y-4 overflow-y-auto overscroll-contain p-4">
				<DrawerTitle class="text-2xl font-semibold text-ink-gray-9">New message</DrawerTitle>
				<DrawerDescription class="sr-only"
					>Write an announcement to your followers.</DrawerDescription
				>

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
				<p
					aria-live="polite"
					class="reach text-sm text-ink-gray-5"
					:class="counting && 'opacity-50'"
				>
					Reaches {{ followerCountLabel(reach) }}
				</p>

				<FormControl
					v-model="draft.subject"
					type="text"
					label="Subject"
					placeholder="Defaults to the community name"
					:disabled="!canWrite"
				/>

				<div class="space-y-2">
					<label class="block text-xs text-ink-gray-5">Message</label>
					<Editor v-model="draft.message" :extensions="richTextExtensions" :editable="canWrite">
						<EditorFixedMenu
							:items="richTextToolbar"
							class="rounded-t-5 border border-b-0 border-outline-gray-2 px-2 py-1"
						/>
						<EditorContent
							class="prose prose-sm min-h-[12rem] max-w-none rounded-b-5 border border-outline-gray-2 px-3 py-2"
						/>
					</Editor>
				</div>

				<DateTimePicker
					v-if="scheduling"
					v-model="draft.scheduled_at"
					class="schedule-field"
					label="Send at"
					:min="minSchedule"
				/>
			</div>

			<template v-if="viewing && canWrite && viewing.status === 'Scheduled'" #footer>
				<Button label="Cancel send" :loading="cancelling" @click="emit('cancel', viewing)" />
			</template>
			<template v-else-if="!viewing" #footer>
				<!-- Keyed on the mode, so a toggle morphs the pair through a short blur rather
				     than swapping two labels in one frame. -->
				<Transition name="mode" mode="out-in">
					<div :key="String(scheduling)" class="flex items-center gap-2">
						<Button
							variant="solid"
							:label="scheduling ? 'Schedule' : 'Send now'"
							:icon-left="scheduling ? 'lucide-mail-clock' : 'lucide-send'"
							:disabled="!canSend"
							:loading="sending"
							@click="send"
						/>
						<Button
							:label="scheduling ? 'Send now instead' : 'Schedule'"
							:icon-left="scheduling ? 'lucide-send' : 'lucide-mail-clock'"
							:disabled="!canWrite"
							@click="scheduling = !scheduling"
						/>
					</div>
				</Transition>
			</template>
		</DrawerContent>
	</Drawer>
</template>

<style scoped>
.reach,
.schedule-field,
.mode-enter-active,
.mode-leave-active {
	--ease-out: cubic-bezier(0.23, 1, 0.32, 1);
}

.reach {
	transition: opacity 150ms var(--ease-out);
}

.schedule-field {
	transition:
		opacity 160ms var(--ease-out),
		transform 160ms var(--ease-out);
}

@starting-style {
	.schedule-field {
		opacity: 0;
		transform: translateY(4px);
	}
}

.mode-enter-active,
.mode-leave-active {
	transition:
		opacity 120ms var(--ease-out),
		filter 120ms var(--ease-out);
}

.mode-enter-from,
.mode-leave-to {
	opacity: 0.7;
	filter: blur(2px);
}

@media (prefers-reduced-motion: reduce) {
	.mode-enter-from,
	.mode-leave-to {
		filter: none;
	}

	@starting-style {
		.schedule-field {
			transform: none;
		}
	}
}
</style>
