import { CLEAR, STRONGEST } from "./sprite"

type Colour = number[]

// How much of the text colour the middle ink takes
const MIDDLE = 0.45
const mix = (from: Colour, to: Colour, amount: number) =>
	from.map((value, i) => value + (to[i] - value) * amount)
const brightness = ([r, g, b]: Colour) => 0.2126 * r + 0.7152 * g + 0.0722 * b

/** "rgb(r g b)" or "color(srgb r g b)" as three numbers from 0 to 1. */
function parseColour(text: string): Colour {
	const numbers = (text.match(/[\d.]+(e-?\d+)?/g) ?? []).slice(0, 3).map(Number)
	return text.startsWith("color(") ? numbers : numbers.map((number) => number / 255)
}

/** The colour of each ink number, mixed from an element's own background and text colours. */
export function inkColours(element: Element): { colours: Uint32Array; onDark: boolean } {
	const { backgroundColor, color } = getComputedStyle(element)
	const [ground, text] = [backgroundColor, color].map(parseColour)
	const middle = mix(ground, text, MIDDLE)
	const colours = new Uint32Array(CLEAR + 1)
	for (let ink = 0; ink <= STRONGEST; ink++) {
		const along = (ink / STRONGEST) * 2
		colours[ink] = pack(along <= 1 ? mix(ground, middle, along) : mix(middle, text, along - 1))
	}
	return { colours, onDark: brightness(ground) < 0.5 }
}

function pack(colour: Colour): number {
	const [r, g, b] = colour.map((value) => Math.round(value * 255))
	return ((255 << 24) | (b << 16) | (g << 8) | r) >>> 0
}
