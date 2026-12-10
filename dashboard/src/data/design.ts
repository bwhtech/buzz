import {
	COLOR_TOKENS,
	type ModeColours,
	type TypographyRow,
	TYPOGRAPHY_ROLES,
} from "@public/js/backgrounds/palettes"
import type { Mode } from "@public/js/backgrounds/runtime"
import { call } from "frappe-ui"

// Read lazily because Vite dev loads boot data onto `window` asynchronously before mount.
export const isEventDesignEnabled = () => Boolean(window.event_design_enabled)

const API = "buzz.api.events.design"

export interface ThemeToken {
	token: string
	type: string
	value: string
	dark_value: string | null
}

export interface DesignEvent {
	name: string
	title: string
	route: string | null
	banner_image: string | null
	start_date: string | null
	start_time: string | null
	end_date: string | null
	end_time: string | null
	time_zone: string | null
	about: string | null
	theme: string | null
}

export interface EventDesign {
	theme_name: string
	is_standard: boolean
	color_scheme: Mode
	background_family: string
	background_style: string
	palette: string | null
	tokens: ThemeToken[]
	typography: TypographyRow[]
}

export type EventDesignResponse =
	| { enabled: false }
	| { enabled: true; event: DesignEvent; design: EventDesign; themes: { name: string }[] }

export type SaveEventDesignInput = Omit<EventDesign, "is_standard">

export const getEventDesign = (event: string) =>
	call<EventDesignResponse>(`${API}.get_event_design`, { event })

export const saveEventDesign = (event: string, design: SaveEventDesignInput) =>
	call<EventDesign>(`${API}.save_event_design`, { event, design })

const FONT_TOKENS: Partial<Record<TypographyRow["role"], string>> = {
	Title: "font-title",
	Display: "font-display",
	Body: "font-body",
}
// tokens.py's Dimension pattern, so a Title size that would fail it never reaches title-size.
const DIMENSION = /^(0|[0-9]*\.?[0-9]+(px|rem|em|ch|%))$/

/** The theme's colour tokens as light/dark pairs; a row without a dark value uses its light one. */
export function coloursFromTokens(tokens: ThemeToken[]): ModeColours {
	const byName = new Map(tokens.map((row) => [row.token, row]))
	return Object.fromEntries(
		COLOR_TOKENS.map((token) => {
			const row = byName.get(token)
			if (!row) throw new Error(`Theme is missing colour token ${token}`)
			return [token, { light: row.value, dark: row.dark_value || row.value }]
		}),
	) as ModeColours
}

/** Typography rows that draw the page as the theme's font tokens already do. */
export function typographyFromTokens(tokens: ThemeToken[]): TypographyRow[] {
	const value = (token: string) => tokens.find((row) => row.token === token)?.value ?? ""
	return TYPOGRAPHY_ROLES.map((role) => ({
		role,
		font_family: value(FONT_TOKENS[role] ?? "font-body"),
		font_weight: "",
		font_style: "normal",
		font_size: role === "Title" ? value("title-size") : "",
		letter_spacing: "",
		line_height: "",
		text_transform: "none",
	}))
}

/**
 * The full token table for save_event_design: every existing row kept (radius, page-width…),
 * the 12 colours replaced by `colours`, and the classic font tokens synced with `typography`.
 */
export function buildTokens(
	existing: ThemeToken[],
	colours: ModeColours,
	typography: TypographyRow[],
): ThemeToken[] {
	const updates = new Map<string, Omit<ThemeToken, "token">>()
	for (const token of COLOR_TOKENS) {
		const { light, dark } = colours[token]
		updates.set(token, { type: "Color", value: light, dark_value: dark })
	}
	for (const row of typography) {
		const token = FONT_TOKENS[row.role]
		if (token && row.font_family)
			updates.set(token, { type: "Font", value: row.font_family, dark_value: null })
		if (row.role === "Title" && DIMENSION.test(row.font_size))
			updates.set("title-size", { type: "Dimension", value: row.font_size, dark_value: null })
	}
	const kept = existing.map((row) => ({ ...row, ...updates.get(row.token) }))
	const names = new Set(existing.map((row) => row.token))
	const added = [...updates]
		.filter(([token]) => !names.has(token))
		.map(([token, row]) => ({ token, ...row }))
	return [...kept, ...added]
}
