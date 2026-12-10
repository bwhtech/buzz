// Keeps text that sits straight on the background readable without a container box: the
// backdrop fades over --page-bg (--bg-opacity) and the ink tokens are nudged to reach AA.

import { contrastRatio } from "./palettes"
import type { Mode } from "./runtime"
import { mixHex } from "./runtime"

export const INK_VARS = [
	"--ink",
	"--ink-title",
	"--ink-strong",
	"--ink-body",
	"--ink-muted",
] as const

export interface PageInks {
	pageBg: string
	title: string
	strong: string
	body: string
	muted: string
}

export interface Readability {
	opacity: number
	ink: Record<(typeof INK_VARS)[number], string>
	worstMuted: number
	worstBody: number
	isInkAdapted: boolean
}

type Nudged = { hex: string; ratio: number; isAdapted: boolean }

/** `base` moved the least toward `pole` that reaches `target` contrast on every cell. */
export function nudgeInk(base: string, cells: string[], target: number, pole: string): Nudged {
	const worst = (hex: string) => Math.min(...cells.map((cell) => contrastRatio(hex, cell)))
	if (worst(base) >= target) return { hex: base, ratio: worst(base), isAdapted: false }
	if (worst(pole) < target) return { hex: pole, ratio: worst(pole), isAdapted: true }
	let low = 0
	let high = 1
	for (let step = 0; step < 8; step++) {
		const middle = (low + high) / 2
		if (worst(mixHex(base, pole, middle)) >= target) high = middle
		else low = middle
	}
	const hex = mixHex(base, pole, high)
	return { hex, ratio: worst(hex), isAdapted: true }
}

/** Backdrop opacities to try, strongest first. Art families cap at 0.8 so the art sits behind the
 * content, and fade further only when the nudged inks still cannot reach AA. */
export function opacityCandidates(family: string): number[] {
	if (family === "minimal") return [1, 0.94, 0.86]
	return [0.8, 0.74, 0.62]
}

/** The opacity a family starts at before its first measurement. */
export const startingOpacity = (family: string) => opacityCandidates(family)[0]

/** Sampled colours whose grid cell centre falls inside `box`, in viewport coordinates. */
export function cellsUnder(
	colours: string[],
	columns: number,
	rows: number,
	box: DOMRect,
): string[] {
	const cells: string[] = []
	for (let row = 0; row < rows; row++) {
		for (let column = 0; column < columns; column++) {
			const x = ((column + 0.5) * innerWidth) / columns
			const y = ((row + 0.5) * innerHeight) / rows
			if (x > box.left && x < box.right && y > box.top && y < box.bottom)
				cells.push(colours[row * columns + column])
		}
	}
	return cells
}

function evaluate(cells: string[], inks: PageInks, opacity: number, pole: string) {
	const blended = cells.map((cell) => mixHex(inks.pageBg, cell, opacity))
	const title = nudgeInk(inks.title, blended, 7, pole)
	const strong = nudgeInk(inks.strong, blended, 7, pole)
	const body = nudgeInk(inks.body, blended, 5.5, pole)
	const muted = nudgeInk(inks.muted, blended, 4.5, pole)
	return { opacity, title, strong, body, muted, isReadable: muted.ratio >= 4.5 && body.ratio >= 5 }
}

/** The strongest backdrop opacity, and the least ink change, that keeps text at AA or better. */
export function chooseReadability(
	cells: string[],
	inks: PageInks,
	mode: Mode,
	family: string,
	current: number,
): Readability {
	const pole = mode === "dark" ? "#ffffff" : "#070709"
	const candidates = opacityCandidates(family)
	const results = candidates.map((opacity) => evaluate(cells, inks, opacity, pole))
	let picked = results.find((result) => result.isReadable) ?? results[results.length - 1]
	// Animated frames shift the samples; keep a still-readable opacity instead of jittering up.
	if (candidates.includes(current) && picked.opacity > current && picked.muted.ratio < 4.9) {
		const kept = evaluate(cells, inks, current, pole)
		if (kept.isReadable) picked = kept
	}
	const { title, strong, body, muted } = picked
	return {
		opacity: picked.opacity,
		ink: {
			"--ink": title.hex,
			"--ink-title": title.hex,
			"--ink-strong": strong.hex,
			"--ink-body": body.hex,
			"--ink-muted": muted.hex,
		},
		worstMuted: muted.ratio,
		worstBody: body.ratio,
		isInkAdapted: [title, strong, body, muted].some((ink) => ink.isAdapted),
	}
}

export function applyReadability(root: HTMLElement, readability: Readability) {
	root.style.setProperty("--bg-opacity", String(readability.opacity))
	for (const name of INK_VARS) root.style.setProperty(name, readability.ink[name])
}

/** Drops the nudged inks so the theme's own tokens show again, e.g. before re-reading them. */
export function clearReadability(root: HTMLElement) {
	for (const name of INK_VARS) root.style.removeProperty(name)
}
