<script setup lang="ts">
import { PALETTES } from "@public/js/backgrounds/palettes"
import { useEventListener } from "@vueuse/core"
import { Dropdown, Popover, Tooltip } from "frappe-ui"
import { computed, h, ref } from "vue"

import DesignAccents from "./DesignAccents.vue"
import {
	LOOKS,
	PAIRING_OPTIONS,
	currentLook,
	fontPatch,
	lookPatch,
	pairingTitleFace,
	thumbColours,
} from "./looks"
import StyleThumb from "./StyleThumb.vue"
import { type EventDesignStudio, pairingOf } from "./useEventDesign"

/** A translucent sheet over the page's foot: the looks, colour and font menus, and the display toggle. */
const props = defineProps<{ studio: EventDesignStudio }>()
const draft = computed(() => props.studio.draft!)

const TILE = { width: 80, height: 53 }
const MODES = [
	{ value: "light", label: __("Light"), icon: "lucide-sun" },
	{ value: "dark", label: __("Dark"), icon: "lucide-moon" },
] as const

const active = computed(() => currentLook(draft.value)?.id)
const pairing = computed(() => pairingOf(draft.value.typography))
const colour = computed(() => ({
	name: draft.value.palette?.startsWith("#")
		? __("Custom")
		: (PALETTES.find((palette) => palette.id === draft.value.palette)?.name ?? ""),
	swatch: props.studio.colours!.accent[draft.value.color_scheme],
}))
const fontName = computed(
	() => PAIRING_OPTIONS.find((item) => item.value === pairing.value)?.label ?? __("Custom"),
)

/** Clicks in the preview frame never reach this document, so a menu closes when focus enters it. */
const openMenu = ref<"colour" | "font" | null>(null)
const bindOpen = (menu: NonNullable<typeof openMenu.value>) => ({
	open: openMenu.value === menu,
	"onUpdate:open": (isOpen: boolean) => (openMenu.value = isOpen ? menu : null),
})
useEventListener(window, "blur", () => (openMenu.value = null))

const fontOptions = computed(() =>
	PAIRING_OPTIONS.map((item) => ({
		label: item.label,
		selected: item.value === pairing.value,
		slots: {
			prefix: () =>
				h(
					"span",
					{
						class: "w-5 text-lg leading-none",
						style: { fontFamily: pairingTitleFace(item.value) },
					},
					"Ag",
				),
		},
		onClick: () => props.studio.update(fontPatch(item.value)),
	})),
)
const CHIP =
	"design-press flex h-11 w-full items-center gap-2.5 rounded-[var(--glass-radius)] bg-[rgb(var(--glass-ink)/0.08)] px-3 text-base transition-colors duration-150 hover:bg-[rgb(var(--glass-ink)/0.12)] focus-visible:outline focus-visible:outline-2 focus-visible:outline-[rgb(var(--glass-ink)/0.6)]"
const VALUE = "truncate text-[rgb(var(--glass-ink)/0.6)]"
const CHEVRON = "lucide-chevrons-up-down size-4 shrink-0 text-[rgb(var(--glass-ink)/0.5)]"
</script>

<template>
	<div
		class="absolute inset-x-0 bottom-0 rounded-t-[var(--glass-radius)] bg-[var(--glass-bg)] px-6 pb-5 pt-2.5 text-[rgb(var(--glass-ink))] shadow-[0_-1px_0_rgb(var(--glass-ink)/0.1)] [backdrop-filter:blur(var(--glass-blur))_saturate(var(--glass-saturate))]"
	>
		<div
			class="mx-auto mb-4 h-1 w-9 rounded-full bg-[rgb(var(--glass-ink)/0.25)]"
			aria-hidden="true"
		/>

		<div class="flex justify-center gap-3" role="radiogroup" :aria-label="__('Theme')">
			<button
				v-for="look in LOOKS"
				:key="look.id"
				type="button"
				role="radio"
				:aria-checked="active === look.id"
				class="design-press flex flex-col items-center gap-1.5 focus-visible:outline-none"
				@click="studio.update(lookPatch(look))"
			>
				<span
					class="block overflow-hidden rounded-6 transition-shadow duration-150"
					:class="
						active === look.id
							? 'shadow-[0_0_0_2px_var(--glass-solid),0_0_0_4px_rgb(var(--glass-ink))]'
							: 'shadow-[0_0_0_1px_rgb(var(--glass-ink)/0.12)] hover:shadow-[0_0_0_1px_rgb(var(--glass-ink)/0.3)]'
					"
				>
					<StyleThumb
						class="block"
						:style="{ width: `${TILE.width}px`, height: `${TILE.height}px` }"
						:family="look.family"
						:background-style="look.style"
						:colors="thumbColours(look.palette, look.mode)"
						:mode="look.mode"
						:width="TILE.width"
						:height="TILE.height"
						:span="900"
						silhouette
					/>
				</span>
				<span
					class="text-p-sm"
					:class="active === look.id ? '' : 'text-[rgb(var(--glass-ink)/0.6)]'"
				>
					{{ look.name }}
				</span>
			</button>
		</div>

		<div class="mx-auto mt-5 grid max-w-[840px] grid-cols-1 gap-2.5 sm:grid-cols-3">
			<Popover side="top" :offset="8" v-bind="bindOpen('colour')">
				<template #trigger>
					<button type="button" :class="CHIP">
						<span
							class="size-5 shrink-0 rounded-full shadow-[inset_0_0_0_1px_rgb(var(--glass-ink)/0.2)]"
							:style="{ background: colour.swatch }"
						/>
						<span class="flex-1 text-left">{{ __("Colour") }}</span>
						<span :class="VALUE">{{ colour.name }}</span>
						<span :class="CHEVRON" />
					</button>
				</template>
				<div class="p-3"><DesignAccents :studio="studio" /></div>
			</Popover>

			<Dropdown
				:options="fontOptions"
				side="top"
				:offset="8"
				match-trigger-width
				v-bind="bindOpen('font')"
			>
				<button type="button" :class="CHIP">
					<span
						class="w-5 shrink-0 text-lg leading-none"
						:style="{ fontFamily: pairingTitleFace(pairing ?? 'classic') }"
					>
						Ag
					</span>
					<span class="flex-1 text-left">{{ __("Font") }}</span>
					<span :class="VALUE">{{ fontName }}</span>
					<span :class="CHEVRON" />
				</button>
			</Dropdown>

			<div
				class="flex h-11 items-center gap-2.5 rounded-[var(--glass-radius)] bg-[rgb(var(--glass-ink)/0.08)] px-3 text-base"
			>
				<span class="lucide-contrast size-5 shrink-0 text-[rgb(var(--glass-ink)/0.8)]" />
				<span class="flex-1">{{ __("Display") }}</span>
				<div
					class="relative -mr-1.5 grid grid-cols-2 rounded-full bg-[rgb(var(--glass-ink)/0.08)] p-0.5"
					role="radiogroup"
					:aria-label="__('Display')"
				>
					<span
						class="absolute inset-y-0.5 left-0.5 w-[calc(50%-2px)] rounded-full bg-[rgb(var(--glass-ink))] transition-transform duration-200 ease-[cubic-bezier(0.23,1,0.32,1)] motion-reduce:transition-none"
						:class="draft.color_scheme === 'dark' && 'translate-x-full'"
						aria-hidden="true"
					/>
					<Tooltip v-for="mode in MODES" :key="mode.value" :text="mode.label">
						<button
							type="button"
							role="radio"
							:aria-checked="draft.color_scheme === mode.value"
							:aria-label="mode.label"
							class="relative grid h-7 w-9 place-items-center rounded-full transition-colors duration-200 focus-visible:outline focus-visible:outline-2 focus-visible:outline-[rgb(var(--glass-ink)/0.6)]"
							:class="
								draft.color_scheme === mode.value
									? 'text-[var(--glass-solid)]'
									: 'text-[rgb(var(--glass-ink)/0.6)] hover:text-[rgb(var(--glass-ink))]'
							"
							@click="studio.update({ color_scheme: mode.value })"
						>
							<span class="size-4" :class="mode.icon" />
						</button>
					</Tooltip>
				</div>
			</div>
		</div>
	</div>
</template>
