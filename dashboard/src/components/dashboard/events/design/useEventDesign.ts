import { STYLES_BY_FAMILY } from "@public/js/backgrounds/catalog"
import {
	type ModeColours,
	PAIRINGS,
	type TypographyRow,
	derivePalette,
	paletteSeeds,
} from "@public/js/backgrounds/palettes"
import type { Mode } from "@public/js/backgrounds/runtime"
import { toast } from "frappe-ui"
import { type UnwrapNestedRefs, computed, ref, shallowRef } from "vue"

import {
	type DesignEvent,
	type EventDesign,
	buildTokens,
	coloursFromTokens,
	getEventDesign,
	saveEventDesign,
	typographyFromTokens,
} from "@/data/design"
import { serverErrorMessage } from "@/utils/serverError"

import { useDraftHistory } from "./useDraftHistory"

/** What the studio edits; tokens are derived from it on save. */
export interface DesignDraft {
	color_scheme: Mode
	family: string
	style: string
	/** A preset id, a #hex accent, or null to keep the theme's own colours. */
	palette: string | null
	/** Empty draws the page with the theme's font tokens. */
	typography: TypographyRow[]
}

const draftOf = (design: EventDesign): DesignDraft => ({
	color_scheme: design.color_scheme,
	family: design.background_family,
	style: design.background_style,
	palette: design.palette,
	// Empty fields come back as null; "" keeps rows comparable with the pairings.
	typography: design.typography.map(
		(row) =>
			Object.fromEntries(
				Object.entries(row).map(([field, value]) => [field, value ?? ""]),
			) as TypographyRow,
	),
})

/** The pairing whose rows the typography matches, or null for custom rows. */
export function pairingOf(typography: TypographyRow[]): string | null {
	const rows = JSON.stringify(typography)
	return Object.keys(PAIRINGS).find((id) => JSON.stringify(PAIRINGS[id].rows) === rows) ?? null
}

/** Loads an event's design, tracks the draft against the saved copy with undo, and saves it. */
export function useEventDesign(eventId: string) {
	const event = shallowRef<DesignEvent | null>(null)
	const saved = shallowRef<EventDesign | null>(null)
	const draft = ref<DesignDraft | null>(null)
	const isEnabled = ref(true)
	const isSaving = ref(false)

	function use(design: EventDesign) {
		saved.value = design
		draft.value = draftOf(design)
	}

	async function load() {
		const response = await getEventDesign(eventId)
		isEnabled.value = response.enabled
		if (!response.enabled) return
		event.value = response.event
		use(response.design)
	}

	const colours = computed<ModeColours | null>(() => {
		if (!draft.value || !saved.value) return null
		const { palette } = draft.value
		return palette ? derivePalette(...paletteSeeds(palette)) : coloursFromTokens(saved.value.tokens)
	})

	/** Typography the page draws with: the draft's rows, else rows matching the theme's tokens. */
	const typography = computed(() => {
		if (!draft.value || !saved.value) return []
		return draft.value.typography.length
			? draft.value.typography
			: typographyFromTokens(saved.value.tokens)
	})

	const isDirty = computed(
		() =>
			Boolean(saved.value && draft.value) &&
			JSON.stringify(draftOf(saved.value!)) !== JSON.stringify(draft.value),
	)

	function update(next: Partial<DesignDraft>) {
		if (!draft.value) return
		const familyChanged = next.family && next.family !== draft.value.family
		Object.assign(draft.value, next)
		if (familyChanged && !next.style) draft.value.style = STYLES_BY_FAMILY[next.family!][0].id
	}

	async function save() {
		if (!isDirty.value || isSaving.value || !saved.value || !draft.value || !colours.value) return
		isSaving.value = true
		try {
			const { color_scheme, family, style, palette, typography: rows } = draft.value
			const design = await saveEventDesign(eventId, {
				theme_name: saved.value.theme_name,
				color_scheme,
				background_family: family,
				background_style: style,
				palette,
				tokens: buildTokens(saved.value.tokens, colours.value, rows),
				typography: rows,
			})
			use(design)
			toast.success(__("Design saved"))
		} catch (error) {
			toast.error(serverErrorMessage(error) || __("Could not save the design"))
		} finally {
			isSaving.value = false
		}
	}

	return {
		event,
		saved,
		draft,
		colours,
		typography,
		isEnabled,
		isDirty,
		isSaving,
		load,
		update,
		save,
		...useDraftHistory(draft, update),
	}
}

/** The studio with its refs unwrapped, as the page hands it to its parts. */
export type EventDesignStudio = UnwrapNestedRefs<ReturnType<typeof useEventDesign>>
