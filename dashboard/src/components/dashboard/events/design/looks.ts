import {
	FONT_STACKS,
	PAIRINGS,
	derivePalette,
	fontsUrl,
	paletteSeeds,
} from "@public/js/backgrounds/palettes"
import type { Colours, Mode } from "@public/js/backgrounds/runtime"

import type { DesignDraft } from "./useEventDesign"

/** A complete look: background, colour, type and mode picked together. */
export interface Look {
	id: string
	name: string
	family: string
	style: string
	palette: string
	pairing: string
	mode: Mode
}

export const LOOKS: Look[] = [
	{
		id: "minimal",
		name: "Minimal",
		family: "minimal",
		style: "solid",
		palette: "obsidian",
		pairing: "classic",
		mode: "light",
	},
	{
		id: "ascii",
		name: "ASCII",
		family: "ambient",
		style: "ascii",
		palette: "emerald",
		pairing: "arcade",
		mode: "dark",
	},
]

export const lookPatch = (look: Look): Partial<DesignDraft> => ({
	family: look.family,
	style: look.style,
	palette: look.palette,
	color_scheme: look.mode,
	...fontPatch(look.pairing),
})

export const fontPatch = (pairing: string): Partial<DesignDraft> => ({
	typography: structuredClone(PAIRINGS[pairing].rows),
})

/** The look whose background the draft uses; colour and font tweaks keep it. */
export const currentLook = (draft: DesignDraft) =>
	LOOKS.find((look) => look.family === draft.family && look.style === draft.style) ?? null

export const paletteTokens = (palette: string | null) => derivePalette(...paletteSeeds(palette))

/** The four colours a thumbnail needs, for any palette id or custom hex. */
export function thumbColours(palette: string | null, mode: Mode): Colours {
	const tokens = paletteTokens(palette)
	return {
		bg: tokens["page-bg"][mode],
		surface: tokens.surface[mode],
		accent: tokens.accent[mode],
		ink: tokens["ink-strong"][mode],
	}
}

export const PAIRING_OPTIONS = Object.entries(PAIRINGS).map(([value, { name }]) => ({
	label: name,
	value,
}))

/** Name of a pairing's title face, such as "League Gothic". */
export const pairingTitleFont = (id: string) =>
	PAIRINGS[id].rows.find((row) => row.role === "Title")!.font_family

/** CSS font stack of a pairing's title face. */
export const pairingTitleFace = (id: string) => FONT_STACKS[pairingTitleFont(id)]

/** Loads every pairing's faces once, so font samples draw in their own type. */
export function loadPairingFaces() {
	const families = Object.values(PAIRINGS).flatMap(({ rows }) => rows.map((row) => row.font_family))
	const url = fontsUrl([...new Set(families)])
	if (!url || document.querySelector(`link[href="${url}"]`)) return
	document.head.append(
		Object.assign(document.createElement("link"), { rel: "stylesheet", href: url }),
	)
}
