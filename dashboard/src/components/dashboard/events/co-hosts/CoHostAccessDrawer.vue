<script setup lang="ts">
import { Avatar, Badge, Button, ErrorMessage, toast } from "frappe-ui"
import { computed, ref, watch } from "vue"

import {
	Drawer,
	DrawerCloseButton,
	DrawerContent,
	DrawerDescription,
	DrawerTitle,
} from "@/components/common/drawer"
import CollaboratorAccessFields from "@/components/dashboard/events/collaborators/CollaboratorAccessFields.vue"
import { useUpdateCoHostAccess } from "@/data/coHosts"
import type { EventHostRef } from "@/types"
import { EVENT_SECTIONS, type SectionLevels } from "@/utils/eventSections"
import { serverErrorMessage } from "@/utils/serverError"

const props = defineProps<{ event: string; coHost: EventHostRef | null }>()
const open = defineModel<boolean>("open", { required: true })
const emit = defineEmits<{ saved: [] }>()

const updateAccess = useUpdateCoHostAccess()
const levels = ref({} as SectionLevels)
const savedLevels = ref("")

function levelsOf(coHost: EventHostRef): SectionLevels {
	const entries = EVENT_SECTIONS.map(({ key }) => [`${key}_access`, coHost.access[key] ?? ""])
	return Object.fromEntries(entries) as SectionLevels
}

watch(open, (isOpen) => {
	if (!isOpen || !props.coHost) return
	updateAccess.reset()
	levels.value = levelsOf(props.coHost)
	savedLevels.value = JSON.stringify(levels.value)
})

const isDirty = computed(() => JSON.stringify(levels.value) !== savedLevels.value)

async function save() {
	if (!props.coHost || !isDirty.value) return
	await updateAccess
		.submit({ event: props.event, team: props.coHost.host, sections: levels.value })
		.catch(() => null)
	if (updateAccess.error) return
	toast.success(__("Access updated for {0}", [props.coHost.label]))
	emit("saved")
	open.value = false
}
</script>

<template>
	<Drawer v-model:open="open" swipe-direction="right">
		<DrawerContent>
			<div class="flex items-center gap-1 p-4 pb-0">
				<DrawerCloseButton />
				<DrawerTitle class="ml-1 truncate text-lg font-semibold text-ink-gray-9">
					{{ __("Co-host access") }}
				</DrawerTitle>
				<DrawerDescription class="sr-only">
					{{ __("Pick the sections this co-host can manage.") }}
				</DrawerDescription>
			</div>

			<div v-if="coHost" class="flex flex-1 flex-col gap-5 overflow-y-auto overscroll-contain p-4">
				<div class="flex items-center gap-3">
					<Avatar
						shape="square"
						size="xl"
						:image="coHost.logo ?? undefined"
						:label="coHost.label"
					/>
					<div class="flex min-w-0 flex-col gap-0.5">
						<div class="flex items-center gap-2">
							<span class="truncate text-base font-medium text-ink-gray-9">{{ coHost.label }}</span>
							<Badge v-if="coHost.status === 'Pending'" size="sm" :label="__('Pending')" />
						</div>
						<span class="text-sm text-ink-gray-5">
							{{
								coHost.kind === "person"
									? __("They get this access.")
									: __("Everyone on {0} gets this access, limited by their role in {0}.", [
											coHost.label,
										])
							}}
						</span>
					</div>
				</div>

				<CollaboratorAccessFields v-model="levels" details-optional />
				<ErrorMessage :message="serverErrorMessage(updateAccess.error)" />
			</div>

			<template #footer>
				<div class="ml-auto flex gap-2">
					<Button variant="subtle" :label="__('Cancel')" @click="open = false" />
					<Button
						variant="solid"
						:label="__('Save changes')"
						:disabled="!isDirty"
						:loading="updateAccess.loading"
						@click="save"
					/>
				</div>
			</template>
		</DrawerContent>
	</Drawer>
</template>
