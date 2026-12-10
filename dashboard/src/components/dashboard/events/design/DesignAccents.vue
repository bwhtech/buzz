<script setup lang="ts">
import { PALETTES } from "@public/js/backgrounds/palettes"
import { Tooltip } from "frappe-ui"
import { computed } from "vue"

import { paletteTokens } from "./looks"
import type { EventDesignStudio } from "./useEventDesign"

/** Every preset accent plus one dot that opens the system colour picker. */
const props = defineProps<{ studio: EventDesignStudio }>()
const draft = computed(() => props.studio.draft!)

const dots = computed(() =>
	PALETTES.map((palette) => ({
		...palette,
		accent: paletteTokens(palette.id).accent[draft.value.color_scheme],
	})),
)
const custom = computed(() => (draft.value.palette?.startsWith("#") ? draft.value.palette : null))

const ring = (isOn: boolean) =>
	isOn
		? "shadow-[0_0_0_2px_var(--surface-base),0_0_0_4px_var(--outline-gray-9)]"
		: "shadow-[inset_0_0_0_1px_rgb(0_0_0/0.1)]"
const DOT =
	"design-press size-[26px] shrink-0 rounded-full focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-outline-gray-8"
</script>

<template>
	<div class="flex flex-wrap items-center gap-2.5">
		<Tooltip v-for="dot in dots" :key="dot.id" :text="dot.name">
			<button
				type="button"
				:class="[DOT, ring(draft.palette === dot.id)]"
				:style="{ background: dot.accent }"
				:aria-label="dot.name"
				:aria-pressed="draft.palette === dot.id"
				@click="studio.update({ palette: dot.id })"
			/>
		</Tooltip>
		<Tooltip :text="__('Any colour')">
			<label
				class="relative cursor-pointer overflow-hidden"
				:class="[DOT, ring(Boolean(custom))]"
				:style="{
					background:
						custom ??
						'conic-gradient(#f43f5e, #f59e0b, #84cc16, #22d3ee, #6366f1, #d946ef, #f43f5e)',
				}"
			>
				<input
					type="color"
					class="absolute -inset-2 size-[calc(100%+16px)] cursor-pointer opacity-0"
					:value="custom ?? '#6366f1'"
					:aria-label="__('Any colour')"
					@input="studio.update({ palette: ($event.target as HTMLInputElement).value })"
				/>
			</label>
		</Tooltip>
	</div>
</template>
