<script setup lang="ts">
import { Button, ErrorMessage, Popover, TextInput, toast } from "frappe-ui"
import { computed, ref, watch } from "vue"

import type { SaveEvent } from "./overviewData"

// An online event's meeting link, in a popover from the row in the slot.
const props = defineProps<{ link: string; save: SaveEvent }>()

const open = ref(false)
const isSaving = ref(false)
const error = ref("")
const draft = ref("")
watch(open, (isOpen) => {
	if (!isOpen) return
	draft.value = props.link
	error.value = ""
})

const canSave = computed(() => {
	const link = draft.value.trim()
	return link !== props.link && /^https?:\/\/\S+$/.test(link)
})

async function submit(link: string | null) {
	isSaving.value = true
	error.value = await props.save({ meeting_link: link })
	isSaving.value = false
	if (!error.value) open.value = false
	else if (!open.value) toast.error(error.value)
}
</script>

<template>
	<Popover v-model:open="open" align="end" :offset="6">
		<template #trigger><slot /></template>
		<form
			class="flex w-[min(320px,calc(100vw-2rem))] flex-col gap-3 p-3"
			@submit.prevent="canSave && submit(draft.trim())"
		>
			<TextInput v-model="draft" type="url" aria-label="Meeting link" placeholder="https://…" />
			<ErrorMessage v-if="error" :message="error" />
			<div class="flex justify-end gap-2">
				<Button
					v-if="link"
					class="mr-auto"
					variant="ghost"
					label="Remove link"
					:disabled="isSaving"
					@click="submit(null)"
				/>
				<Button
					type="submit"
					variant="solid"
					label="Save link"
					:loading="isSaving"
					:disabled="!canSave"
				/>
			</div>
		</form>
	</Popover>
</template>
