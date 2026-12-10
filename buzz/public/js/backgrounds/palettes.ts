// Palettes, font pairings and contrast maths for the page designer. FONT_STACKS,
// GOOGLE_FONT_FAMILIES and the typography bounds mirror buzz_theme/tokens.py and typography.py.

import { hexToRgb, luminance, mixHex, toHex } from "./runtime"

export const COLOR_TOKENS = [
	"page-bg",
	"surface",
	"surface-raised",
	"border",
	"ink",
	"ink-title",
	"ink-strong",
	"ink-body",
	"ink-muted",
	"accent",
	"accent-hover",
	"accent-ink",
] as const

export type ColorToken = (typeof COLOR_TOKENS)[number]
export type ModeColours = Record<ColorToken, { light: string; dark: string }>

export interface Palette {
	id: string
	name: string
	/** Page background, surface and accent, as the dark mode reads them. */
	seeds: [string, string, string]
}

export const PALETTES: Palette[] = [
	{ id: "obsidian", name: "Obsidian", seeds: ["#0b0b0c", "#151517", "#e7e5e4"] },
	{ id: "amber", name: "Amber", seeds: ["#140f08", "#1d160c", "#f59e0b"] },
	{ id: "violet", name: "Violet", seeds: ["#0d0a18", "#151127", "#a78bfa"] },
	{ id: "crimson", name: "Crimson", seeds: ["#150a0c", "#1f1013", "#fb7185"] },
	{ id: "emerald", name: "Emerald", seeds: ["#07130f", "#0d1c17", "#34d399"] },
	{ id: "ocean", name: "Ocean", seeds: ["#06101a", "#0b1826", "#38bdf8"] },
	{ id: "rose", name: "Rose", seeds: ["#170b12", "#22111b", "#f472b6"] },
	{ id: "terracotta", name: "Terracotta", seeds: ["#160d09", "#21140e", "#e9825f"] },
	{ id: "cobalt", name: "Cobalt", seeds: ["#070b1a", "#0d1428", "#7b93ff"] },
	{ id: "sage", name: "Sage", seeds: ["#0d110d", "#151b15", "#a7b98c"] },
]

/** Seeds for a custom accent: near-black page and surface with a hint of the accent. */
export const customSeeds = (accent: string): [string, string, string] => [
	mixHex("#0b0b0d", accent, 0.07),
	mixHex("#141417", accent, 0.08),
	accent,
]

/** A stored palette value (preset id or #hex) as seeds; unknown values fall back to the first preset. */
export function paletteSeeds(palette: string | null | undefined): [string, string, string] {
	if (palette?.startsWith("#")) return customSeeds(palette)
	return (PALETTES.find((entry) => entry.id === palette) ?? PALETTES[0]).seeds
}

export const FONT_STACKS: Record<string, string> = {
	"League Gothic": "League Gothic, Impact, sans-serif",
	Inter: "Inter, Inter Fallback, system-ui, sans-serif",
	Newsreader: "Newsreader, Georgia, serif",
	System: "system-ui, sans-serif",
	Georgia: "Georgia, serif",
	Monospace: "ui-monospace, monospace",
	Fraunces: "Fraunces, Georgia, serif",
	"Playfair Display": "Playfair Display, Georgia, serif",
	"Instrument Serif": "Instrument Serif, Georgia, serif",
	"Space Grotesk": "Space Grotesk, Inter, system-ui, sans-serif",
	Syne: "Syne, Inter, system-ui, sans-serif",
	Silkscreen: "Silkscreen, ui-monospace, monospace",
	"JetBrains Mono": "JetBrains Mono, ui-monospace, monospace",
}

/** Google Fonts axis spec per font; League Gothic ships with Buzz and the rest are system fonts. */
export const GOOGLE_FONT_FAMILIES: Record<string, string> = {
	Inter: "ital,wght@0,300..800;1,300..800",
	Newsreader: "ital,wght@0,300..800;1,300..800",
	Fraunces: "ital,wght@0,300..800;1,300..800",
	"Playfair Display": "ital,wght@0,400..800;1,400..800",
	"Instrument Serif": "ital@0;1",
	"Space Grotesk": "wght@300..700",
	Syne: "wght@400..800",
	Silkscreen: "wght@400;700",
	"JetBrains Mono": "ital,wght@0,300..800;1,300..800",
}

/** One Google Fonts stylesheet for `families`, as typography.py's fonts_url builds it. */
export function fontsUrl(families: string[]): string | null {
	const loaded = [...new Set(families)].filter((family) => family in GOOGLE_FONT_FAMILIES).sort()
	if (!loaded.length) return null
	const query = loaded
		.map((family) => `family=${family.replaceAll(" ", "+")}:${GOOGLE_FONT_FAMILIES[family]}`)
		.join("&")
	return `https://fonts.googleapis.com/css2?${query}&display=swap`
}

export const TYPOGRAPHY_ROLES = ["Title", "Display", "Body", "Highlight"] as const
export const FONT_WEIGHTS = ["", "300", "400", "500", "600", "700", "800"]
export const FONT_STYLES = ["normal", "italic"]
export const TEXT_TRANSFORMS = ["none", "uppercase", "lowercase", "capitalize"]

export interface TypographyRow {
	role: (typeof TYPOGRAPHY_ROLES)[number]
	font_family: string
	font_weight: string
	font_style: string
	font_size: string
	letter_spacing: string
	line_height: string
	text_transform: string
}

type MeasureField = "font_size" | "letter_spacing" | "line_height"
const RANGES: Record<MeasureField, Record<string, [number, number]>> = {
	font_size: { px: [10, 96], rem: [0.6, 6] },
	letter_spacing: { em: [-0.1, 0.3], px: [-4, 12], "": [0, 0] },
	line_height: { "": [0.95, 2.0] },
}
const MEASURE = /^(-?[0-9]*\.?[0-9]+)(px|rem|em)?$/

/** True when a typography measure is empty or inside typography.py's allowed range. */
export function isValidMeasure(field: MeasureField, value: string): boolean {
	if (!value) return true
	const match = MEASURE.exec(value)
	const range = match && RANGES[field][match[2] || ""]
	if (!match || !range) return false
	const number = Number(match[1])
	return number >= range[0] && number <= range[1]
}

const row = (
	role: TypographyRow["role"],
	font_family: string,
	rest: Partial<TypographyRow> = {},
): TypographyRow => ({
	role,
	font_family,
	font_weight: "",
	font_style: "normal",
	font_size: "",
	letter_spacing: "",
	line_height: "",
	text_transform: "none",
	...rest,
})

const CAPS = { letter_spacing: "0.08em", text_transform: "uppercase" }

export const PAIRINGS: Record<string, { name: string; rows: TypographyRow[] }> = {
	classic: {
		name: "Classic",
		rows: [
			row("Title", "League Gothic", { font_size: "40px" }),
			row("Display", "Inter"),
			row("Body", "Inter"),
			row("Highlight", "Inter"),
		],
	},
	editorial: {
		name: "Editorial",
		rows: [
			row("Title", "Instrument Serif", {
				font_weight: "400",
				font_size: "56px",
				letter_spacing: "-0.025em",
				line_height: "1.04",
			}),
			row("Display", "Instrument Serif", { font_weight: "400", font_size: "24px" }),
			row("Body", "Inter", { line_height: "1.65" }),
			row("Highlight", "JetBrains Mono", { ...CAPS, font_size: "11px", letter_spacing: "0.1em" }),
		],
	},
	tech: {
		name: "Modern",
		rows: [
			row("Title", "Space Grotesk", {
				font_weight: "700",
				font_size: "44px",
				letter_spacing: "-0.02em",
				line_height: "1.06",
			}),
			row("Display", "Space Grotesk", { font_weight: "600" }),
			row("Body", "Inter"),
			row("Highlight", "JetBrains Mono", { ...CAPS, font_weight: "500", font_size: "11px" }),
		],
	},
	warm: {
		name: "Warm Serif",
		rows: [
			row("Title", "Fraunces", {
				font_weight: "600",
				font_size: "46px",
				letter_spacing: "-0.01em",
				line_height: "1.08",
			}),
			row("Display", "Fraunces", { font_weight: "600" }),
			row("Body", "Inter"),
			row("Highlight", "Inter"),
		],
	},
	mono: {
		name: "Mono",
		rows: [
			row("Title", "JetBrains Mono", {
				font_weight: "600",
				font_size: "38px",
				letter_spacing: "-0.03em",
				line_height: "1.1",
			}),
			row("Display", "JetBrains Mono", { font_weight: "600" }),
			row("Body", "Inter"),
			row("Highlight", "JetBrains Mono", { ...CAPS, font_size: "11px" }),
		],
	},
	arcade: {
		name: "Arcade",
		rows: [
			row("Title", "Silkscreen", {
				font_weight: "400",
				font_size: "38px",
				letter_spacing: "0.01em",
				line_height: "1.12",
				text_transform: "uppercase",
			}),
			row("Display", "Space Grotesk", { font_weight: "700" }),
			row("Body", "Space Grotesk"),
			row("Highlight", "Silkscreen", {
				font_size: "10px",
				letter_spacing: "0.06em",
				text_transform: "uppercase",
			}),
		],
	},
}

export function contrastRatio(a: string, b: string): number {
	const first = luminance(a)
	const second = luminance(b)
	return (Math.max(first, second) + 0.05) / (Math.min(first, second) + 0.05)
}

function rgbToHsl([r, g, b]: number[]): [number, number, number] {
	const [red, green, blue] = [r / 255, g / 255, b / 255]
	const max = Math.max(red, green, blue)
	const min = Math.min(red, green, blue)
	const lightness = (max + min) / 2
	if (max === min) return [0, 0, lightness]
	const delta = max - min
	const saturation = lightness > 0.5 ? delta / (2 - max - min) : delta / (max + min)
	let hue = (red - green) / delta + 4
	if (max === red) hue = (green - blue) / delta + (green < blue ? 6 : 0)
	else if (max === green) hue = (blue - red) / delta + 2
	return [hue / 6, saturation, lightness]
}

function hueChannel(p: number, q: number, offset: number): number {
	const t = (offset + 1) % 1
	if (t < 1 / 6) return p + (q - p) * 6 * t
	if (t < 1 / 2) return q
	if (t < 2 / 3) return p + (q - p) * (2 / 3 - t) * 6
	return p
}

function hslToHex(hue: number, saturation: number, lightness: number): string {
	const q =
		lightness < 0.5 ? lightness * (1 + saturation) : lightness + saturation - lightness * saturation
	const p = 2 * lightness - q
	const channels =
		saturation === 0
			? [lightness, lightness, lightness]
			: [hue + 1 / 3, hue, hue - 1 / 3].map((offset) => hueChannel(p, q, offset))
	return toHex(channels.map((value) => value * 255))
}

function withLightness(hex: string, lightness: number, saturationScale = 1): string {
	const [hue, saturation] = rgbToHsl(hexToRgb(hex))
	return hslToHex(hue, Math.min(1, saturation * saturationScale), lightness)
}

/** Moves `colour` toward `toward` until it reaches `minimum` contrast against `against`. */
function ensureContrast(colour: string, against: string, minimum: number, toward: string): string {
	let current = colour
	for (let step = 0; step < 20 && contrastRatio(current, against) < minimum; step++)
		current = mixHex(current, toward, 0.12)
	return current
}

function modeTokens(
	bg: string,
	surface: string,
	accent: string,
	mode: "light" | "dark",
): Record<ColorToken, string> {
	const extreme = mode === "dark" ? "#ffffff" : "#000000"
	const ink = (amount: number, minimum: number) =>
		ensureContrast(mixHex(bg, extreme, amount), surface, minimum, extreme)
	const accentColour = ensureContrast(accent, bg, 3, extreme)
	const isWhiteLabel =
		contrastRatio("#ffffff", accentColour) >= contrastRatio("#111111", accentColour)
	return {
		"page-bg": bg,
		surface,
		"surface-raised": mixHex(surface, extreme, mode === "dark" ? 0.07 : 0.04),
		border: mixHex(bg, extreme, mode === "dark" ? 0.16 : 0.11),
		ink: ink(0.94, 12),
		"ink-title": ink(0.96, 12),
		"ink-strong": ink(0.86, 9),
		"ink-body": ink(0.72, 6),
		"ink-muted": ink(0.55, 4.5),
		accent: accentColour,
		"accent-hover": mixHex(accentColour, extreme, 0.16),
		"accent-ink": isWhiteLabel ? "#ffffff" : mixHex(bg, "#000000", 0.85),
	}
}

/** All 12 light and dark colour tokens from three seeds; the seeds keep the mode they read as. */
export function derivePalette(pageBg: string, surface: string, accent: string): ModeColours {
	const seedMode = luminance(pageBg) < 0.2 ? "dark" : "light"
	const otherMode = seedMode === "dark" ? "light" : "dark"
	const accentLightness = rgbToHsl(hexToRgb(accent))[2]
	const otherBg = withLightness(pageBg, otherMode === "dark" ? 0.07 : 0.98, 0.5)
	const otherSurface = withLightness(surface, otherMode === "dark" ? 0.1 : 1, 0.5)
	const otherAccent = withLightness(
		accent,
		otherMode === "dark" ? Math.max(0.62, accentLightness) : Math.min(0.42, accentLightness),
	)
	const byMode = {
		[seedMode]: modeTokens(pageBg, surface, accent, seedMode),
		[otherMode]: modeTokens(otherBg, otherSurface, otherAccent, otherMode),
	} as Record<"light" | "dark", Record<ColorToken, string>>
	return Object.fromEntries(
		COLOR_TOKENS.map((token) => [token, { light: byMode.light[token], dark: byMode.dark[token] }]),
	) as ModeColours
}
