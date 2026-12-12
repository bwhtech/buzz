<script setup lang="ts">
import { Button, DateTimePicker, FormControl, dayjsLocal } from "frappe-ui"
import { Editor, EditorContent, EditorFixedMenu } from "frappe-ui/editor"
import { computed, ref, watch } from "vue"

import {
	Drawer,
	DrawerCloseButton,
	DrawerContent,
	DrawerDescription,
	DrawerTitle,
} from "@/components/common/drawer"
import { hasText } from "@/utils/communicationText"
import { richTextExtensions, richTextToolbar } from "@/utils/richTextEditor"

const props = withDefaults(
	defineProps<{
		viewing: { subject?: string | null; message: string } | null
		viewedByline?: string
		composeDescription: string
		subjectPlaceholder: string
		canWrite: boolean
		sending: boolean
		canComposeExtra?: boolean
		hasViewFooter?: boolean
	}>(),
	{
		viewedByline: "",
		canComposeExtra: true,
		hasViewFooter: false,
	},
)
const open = defineModel<boolean>("open", { required: true })
const subject = defineModel<string>("subject", { required: true })
const message = defineModel<string>("message", { required: true })
const scheduledAt = defineModel<string>("scheduledAt", { required: true })
const emit = defineEmits<{ send: [] }>()

// Scheduling is a mode of the footer rather than a field: most messages go out now, so
// the picker only appears once asked for, and clearing it sends now again.
const scheduling = ref(false)
watch(open, (isOpen) => isOpen && (scheduling.value = !!scheduledAt.value))
const minSchedule = dayjsLocal().format("YYYY-MM-DD HH:mm:ss")

const canSend = computed(
	() =>
		props.canWrite &&
		hasText(message.value) &&
		props.canComposeExtra &&
		!props.sending &&
		(!scheduling.value || !!scheduledAt.value),
)

const showFooter = computed(() => !props.viewing || props.hasViewFooter)

function send() {
	if (!scheduling.value) scheduledAt.value = ""
	emit("send")
}
</script>

<template>
	<Drawer v-model:open="open" swipe-direction="right">
		<DrawerContent size="lg" :close-on-outside-click="!!viewing">
			<div class="flex items-center gap-2 p-4 pb-0">
				<DrawerCloseButton />
			</div>

			<!-- Reading a sent or scheduled message -->
			<div
				v-if="viewing"
				class="flex flex-1 flex-col space-y-4 overflow-y-auto overscroll-contain p-4"
			>
				<DrawerTitle class="text-2xl font-semibold text-pretty text-ink-gray-9">
					{{ viewing.subject || "No subject" }}
				</DrawerTitle>
				<DrawerDescription class="text-base text-ink-gray-5">
					{{ viewedByline }}
				</DrawerDescription>

				<slot name="view-meta" />

				<!-- The same editor, read-only, rather than v-html: tiptap parses the stored
				     HTML into its own schema, so only what the composer can produce is rendered. -->
				<Editor :model-value="viewing.message" :extensions="richTextExtensions" :editable="false">
					<EditorContent
						class="prose prose-sm max-w-none text-base leading-[1.6] text-ink-gray-7"
					/>
				</Editor>
			</div>

			<!-- Composing -->
			<div v-else class="flex flex-1 flex-col space-y-4 overflow-y-auto overscroll-contain p-4">
				<DrawerTitle class="text-2xl font-semibold text-ink-gray-9">New message</DrawerTitle>
				<DrawerDescription class="sr-only">{{ composeDescription }}</DrawerDescription>

				<slot name="compose-audience" />

				<FormControl
					v-model="subject"
					type="text"
					label="Subject"
					:placeholder="subjectPlaceholder"
					:disabled="!canWrite"
				/>

				<div class="space-y-2">
					<label class="block text-xs text-ink-gray-5">Message</label>
					<Editor v-model="message" :extensions="richTextExtensions" :editable="canWrite">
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
					v-model="scheduledAt"
					class="schedule-field"
					label="Send at"
					:min="minSchedule"
				/>
			</div>

			<template v-if="showFooter" #footer>
				<slot v-if="viewing" name="view-footer" />
				<!-- Keyed on the mode, so a toggle morphs the pair through a short blur rather
				     than swapping two labels in one frame. -->
				<Transition v-else name="mode" mode="out-in">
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
:slotted(.reach),
.schedule-field,
.mode-enter-active,
.mode-leave-active {
	--ease-out: cubic-bezier(0.23, 1, 0.32, 1);
}

:slotted(.reach) {
	transition: opacity 150ms var(--ease-out);
}

/* Asked for, then shown: the field rises into the gap the footer's button opened. */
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
