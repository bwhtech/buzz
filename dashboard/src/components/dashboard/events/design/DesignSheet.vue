<script setup lang="ts">
import { PALETTES } from "@public/js/backgrounds/palettes"
import { useEventListener } from "@vueuse/core"
import { Popover } from "frappe-ui"
import { computed, ref } from "vue"

import DesignAccents from "./DesignAccents.vue"
import {
	LOOKS,
	PAIRING_OPTIONS,
	currentLook,
	fontPatch,
	lookPatch,
	pairingTitleFace,
	pairingTitleFont,
	thumbColours,
} from "./looks"
import StyleThumb from "./StyleThumb.vue"
import { type EventDesignStudio, pairingOf } from "./useEventDesign"

/** A translucent sheet over the page's foot: the looks, colour and font menus, and the display toggle. */
const props = defineProps<{ studio: EventDesignStudio }>()
const draft = computed(() => props.studio.draft!)

const TILE = { width: 80, height: 53 }
const MODES = [
	{ value: "light", icon: "lucide-sun" },
	{ value: "dark", icon: "lucide-moon" },
] as const

const isDark = computed(() => draft.value.color_scheme === "dark")
const active = computed(() => currentLook(draft.value)?.id)
const pairing = computed(() => pairingOf(draft.value.typography))
const colour = computed(() => ({
	name: draft.value.palette?.startsWith("#")
		? __("Custom")
		: (PALETTES.find((palette) => palette.id === draft.value.palette)?.name ?? ""),
	swatch: props.studio.colours!.accent[draft.value.color_scheme],
}))
const fontName = computed(() => (pairing.value ? pairingTitleFont(pairing.value) : __("Custom")))

/** Clicks in the preview frame never reach this document, so a menu closes when focus enters it. */
const openMenu = ref<"colour" | "font" | null>(null)
const bindOpen = (menu: NonNullable<typeof openMenu.value>) => ({
	open: openMenu.value === menu,
	"onUpdate:open": (isOpen: boolean) => (openMenu.value = isOpen ? menu : null),
})
useEventListener(window, "blur", () => (openMenu.value = null))

const CHIP =
	"design-press flex h-8 items-center gap-2 rounded-full bg-[rgb(var(--glass-ink)/0.08)] pl-2 pr-3 text-sm transition-colors duration-150 hover:bg-[rgb(var(--glass-ink)/0.12)] focus-visible:outline focus-visible:outline-2 focus-visible:outline-[rgb(var(--glass-ink)/0.6)]"
const CHEVRON = "lucide-chevron-down -mr-1 size-3.5 shrink-0 text-[rgb(var(--glass-ink)/0.5)]"
</script>

<template>
	<div
		class="absolute inset-x-0 bottom-0 rounded-t-[var(--glass-radius)] bg-[var(--glass-bg)] px-6 pb-4 pt-2.5 text-[rgb(var(--glass-ink))] shadow-[0_-1px_0_rgb(var(--glass-ink)/0.1)] [backdrop-filter:blur(var(--glass-blur))_saturate(var(--glass-saturate))]"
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

		<div class="mt-4 flex flex-wrap justify-center gap-2">
			<Popover side="top" align="center" :offset="8" v-bind="bindOpen('colour')">
				<template #trigger>
					<button type="button" :class="CHIP" :aria-label="__('Colour')">
						<span
							class="size-4 shrink-0 rounded-full shadow-[inset_0_0_0_1px_rgb(var(--glass-ink)/0.2)]"
							:style="{ background: colour.swatch }"
						/>
						<span>{{ colour.name }}</span>
						<span :class="CHEVRON" />
					</button>
				</template>
				<div class="p-3"><DesignAccents :studio="studio" /></div>
			</Popover>

			<Popover side="top" align="center" :offset="8" v-bind="bindOpen('font')">
				<template #trigger>
					<button type="button" :class="CHIP" :aria-label="__('Font')">
						<span
							class="text-base leading-none"
							:style="{ fontFamily: pairingTitleFace(pairing ?? 'classic') }"
						>
							Ag
						</span>
						<span>{{ fontName }}</span>
						<span :class="CHEVRON" />
					</button>
				</template>
				<div class="grid grid-cols-3 gap-1.5 p-2" role="radiogroup" :aria-label="__('Font')">
					<button
						v-for="item in PAIRING_OPTIONS"
						:key="item.value"
						type="button"
						role="radio"
						:aria-checked="item.value === pairing"
						class="flex w-28 flex-col items-center gap-1.5 rounded-8 px-2 py-3 transition-colors duration-150 focus-visible:outline focus-visible:outline-2 focus-visible:outline-outline-gray-3"
						:class="
							item.value === pairing
								? 'bg-surface-gray-3 text-ink-gray-9'
								: 'text-ink-gray-7 hover:bg-surface-gray-2'
						"
						@click="studio.update(fontPatch(item.value))"
					>
						<span
							class="text-2xl leading-none"
							:style="{ fontFamily: pairingTitleFace(item.value) }"
						>
							Ag
						</span>
						<span class="truncate text-p-xs">{{ pairingTitleFont(item.value) }}</span>
					</button>
				</div>
			</Popover>

			<button
				type="button"
				role="switch"
				:aria-checked="isDark"
				:aria-label="__('Dark display')"
				:class="CHIP"
				@click="studio.update({ color_scheme: isDark ? 'light' : 'dark' })"
			>
				<span
					class="relative grid h-5 w-9 grid-cols-2 place-items-center rounded-full bg-[rgb(var(--glass-ink)/0.1)]"
					aria-hidden="true"
				>
					<span
						class="absolute left-0.5 top-0.5 size-4 rounded-full bg-[rgb(var(--glass-ink))] transition-transform duration-200 ease-[cubic-bezier(0.23,1,0.32,1)] motion-reduce:transition-none"
						:class="isDark && 'translate-x-4'"
					/>
					<span
						v-for="mode in MODES"
						:key="mode.value"
						class="relative size-3 transition-colors duration-200"
						:class="[
							mode.icon,
							draft.color_scheme === mode.value
								? 'text-[var(--glass-solid)]'
								: 'text-[rgb(var(--glass-ink)/0.5)]',
						]"
					/>
				</span>
				<span>{{ isDark ? __("Dark") : __("Light") }}</span>
			</button>
		</div>
	</div>
</template>
