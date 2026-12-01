<script setup lang="ts">
import { computed, watch } from "vue"

import CollaboratorAccessFields from "@/components/dashboard/events/collaborators/CollaboratorAccessFields.vue"
import type { SectionLevel } from "@/types"
import type { SectionLevels } from "@/utils/eventSections"

export type AccessPreset = "Listed" | "View" | "Manager" | "Custom"

const preset = defineModel<AccessPreset>("preset", { required: true })
const sections = defineModel<SectionLevels>("sections", { required: true })

const PRESETS: { value: AccessPreset; label: string; icon: string; description: string }[] = [
	{
		value: "Listed",
		label: __("Listing only"),
		icon: "lucide-list",
		description: __("Shown as a host on the event page. No dashboard access."),
	},
	{
		value: "View",
		label: __("Non-manager"),
		icon: "lucide-user-check",
		description: __("Views everything in the dashboard. Changes nothing."),
	},
	{
		value: "Manager",
		label: __("Manager"),
		icon: "lucide-user-cog",
		description: __("Full manage access to the event."),
	},
	{
		value: "Custom",
		label: __("Custom"),
		icon: "lucide-sliders-horizontal",
		description: __("Pick a level for each section."),
	},
]

// Each preset is one level for every section. Picking one fills the toggles, and toggles
// that land on one level everywhere select that preset.
const PRESET_LEVELS: Record<Exclude<AccessPreset, "Custom">, SectionLevel | ""> = {
	Listed: "",
	View: "View",
	Manager: "Edit",
}

const customOpen = computed(() => preset.value === "Custom")
const isSelected = (value: AccessPreset) => preset.value === value

watch(
	preset,
	(value) => {
		if (value === "Custom") return
		const level = PRESET_LEVELS[value]
		for (const key of Object.keys(sections.value) as (keyof SectionLevels)[])
			sections.value[key] = level
	},
	{ immediate: true },
)

watch(
	() => ({ ...sections.value }),
	(levels) => {
		const values = new Set(Object.values(levels))
		const match = (Object.keys(PRESET_LEVELS) as (keyof typeof PRESET_LEVELS)[]).find(
			(key) => values.size === 1 && values.has(PRESET_LEVELS[key]),
		)
		if (customOpen.value && match) preset.value = match
	},
)
</script>

<template>
	<div role="radiogroup" :aria-label="__('Access')" class="flex flex-col gap-2">
		<div
			v-for="option in PRESETS"
			:key="option.value"
			class="rounded-5 border transition-[border-color,background-color] duration-150"
			:class="
				isSelected(option.value)
					? 'border-outline-gray-8 bg-surface-gray-1'
					: 'border-outline-gray-2 hover:border-outline-gray-3'
			"
		>
			<button
				type="button"
				role="radio"
				:aria-checked="isSelected(option.value)"
				class="option flex w-full items-center gap-3 rounded-5 px-4 py-3 text-left"
				@click="preset = option.value"
			>
				<span :class="option.icon" class="size-5 shrink-0 text-ink-gray-7" aria-hidden="true" />
				<span class="min-w-0 flex-1">
					<span class="block text-base font-medium text-ink-gray-9">{{ option.label }}</span>
					<!-- The other options shrink to their names while the custom toggles are open. -->
					<span class="expander" :data-open="!customOpen || option.value === 'Custom'">
						<span>
							<span class="block pt-0.5 text-sm text-ink-gray-5">{{ option.description }}</span>
						</span>
					</span>
				</span>
				<span
					class="grid size-5 shrink-0 place-items-center rounded-full bg-surface-gray-7 text-ink-base transition-[opacity,transform] duration-150"
					:class="isSelected(option.value) ? 'scale-100 opacity-100' : 'scale-75 opacity-0'"
					aria-hidden="true"
				>
					<span class="lucide-check size-3" />
				</span>
			</button>

			<div
				v-if="option.value === 'Custom'"
				class="expander"
				:data-open="customOpen"
				:inert="!customOpen"
			>
				<div>
					<div class="mx-4 mb-2">
						<CollaboratorAccessFields v-model="sections" details-optional />
					</div>
				</div>
			</div>
		</div>
	</div>
</template>

<style scoped>
/* Height follows content: grid rows move between 0fr and 1fr. Closing is quicker. */
.expander {
	display: grid;
	grid-template-rows: 0fr;
	opacity: 0;
	transition:
		grid-template-rows 160ms cubic-bezier(0.23, 1, 0.32, 1),
		opacity 100ms ease-out;
}
.expander[data-open="true"] {
	grid-template-rows: 1fr;
	opacity: 1;
	transition:
		grid-template-rows 240ms cubic-bezier(0.23, 1, 0.32, 1),
		opacity 200ms ease-out 40ms;
}
.expander > * {
	min-height: 0;
	overflow: hidden;
}

.option {
	transition: transform 160ms cubic-bezier(0.23, 1, 0.32, 1);
}
.option:active {
	transform: scale(0.99);
}

@media (prefers-reduced-motion: reduce) {
	.expander,
	.expander[data-open="true"] {
		transition: opacity 150ms ease;
	}
}
</style>
