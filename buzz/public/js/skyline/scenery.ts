import { BLOCKS_WIDTH, drawBlocks } from "./blocks"
import { drawArt } from "./drawing"
import type { Frame, Standing } from "./frame"
import { type PropName, PROPS } from "./props"
import { seeded } from "./random"
import type { Gap } from "./row"
import { flatSprite, type Sprite } from "./sprite"

const FURNITURE: PropName[] = ["neem", "lamp", "banyan", "stall", "shrub", "lamp", "palm"]
const FURNITURE_STEP = 19
const OFF_SCREEN = 40

/** What moves, how many art pixels a second (below zero goes left), and where along its way it starts. */
type Mover = [name: PropName, speed: number, start: number]
const TRAFFIC: Mover[] = [
	["bus", 12, 0.18],
	["autorickshaw", 15, 0.5],
	["scooter", 19, 0.78],
	["autorickshaw", -14, 0.4],
	["scooter", -18, 0.68],
]
const WALKERS = [
	[3, 0.05],
	[-3, 0.2],
	[4, 0.33],
	[-4, 0.52],
	[3, 0.7],
	[-3, 0.9],
]
// The last number is how far down the water it floats
const BOATS: [...Mover, down: number][] = [
	["rowboat", 2.4, 0.22, 13],
	["dhow", -3.2, 0.6, 24],
	["rowboat", -2, 0.86, 17],
]
// Speed, start and height of each flock, then where each bird flies in it
const FLOCKS = [
	[7, 0.15, 34],
	[-6, 0.7, 20],
]
const FLOCK = [
	[0, 0],
	[11, -5],
	[20, 1],
	[31, -4],
]
// Start, height, width and speed
const CLOUDS = [
	[0.1, 40, 66, 1.6],
	[0.36, 22, 40, 1],
	[0.6, 30, 54, 1.3],
	[0.86, 44, 78, 2.1],
]

/** Everything that is not a city. */
export class Scenery {
	private readonly sprites: Record<PropName, Sprite>
	private readonly blocks = drawBlocks(seeded(23))

	constructor(onDark: boolean) {
		const entries = Object.entries(PROPS).map(([name, art]) => [
			name,
			flatSprite(drawArt(art), onDark),
		])
		this.sprites = Object.fromEntries(entries)
	}

	drawSky(frame: Frame, time: number) {
		const span = frame.width + 90
		for (const [start, y, width, speed] of CLOUDS) {
			frame.cloud(((start * span + time * speed) % span) - 80, y, width)
		}
		for (const [speed, start, y] of FLOCKS) {
			FLOCK.forEach(([dx, dy], i) => {
				const wing = Math.floor(time * 3 + i * 0.7) % 2 ? "birdUp" : "birdDown"
				this.pass(frame, [wing, speed, start], y + dy, time, {}, dx)
			})
		}
	}

	drawBlocks(frame: Frame, standing: Standing) {
		for (let left = 0; left < frame.width; left += BLOCKS_WIDTH) {
			frame.stand(this.blocks, left, frame.horizon, standing)
		}
	}

	/** Trees and street furniture, so no two cities meet at a bare seam. */
	drawStreet(frame: Frame, gaps: Gap[], standing: Standing) {
		for (const { from, to, seed } of gaps) {
			const random = seeded(seed)
			const first = Math.floor(random() * FURNITURE.length)
			const count = Math.max(Math.round((to - from) / FURNITURE_STEP), 1)
			for (let i = 0; i < count; i++) {
				const sprite = this.sprites[FURNITURE[(first + i) % FURNITURE.length]]
				const nudge = count > 1 ? random() * 6 - 3 : 0
				const middle = from + ((i + 0.5) / count) * (to - from) + nudge
				frame.stand(sprite, Math.round(middle - sprite.width / 2), frame.horizon, standing)
			}
		}
	}

	drawTraffic(frame: Frame, time: number, standing: Standing) {
		const stride = Math.floor(time * 5) % 2 ? "walkerApart" : "walkerTogether"
		for (const [speed, start] of WALKERS) {
			this.pass(frame, [stride, speed, start], frame.horizon, time, standing)
		}
		for (const mover of TRAFFIC) this.pass(frame, mover, frame.horizon, time, standing)
	}

	drawBoats(frame: Frame, time: number) {
		for (const [name, speed, start, down] of BOATS) {
			const bob = Math.round(Math.sin(time * 1.4 + start * 9) * 0.6)
			this.pass(frame, [name, speed, start], frame.horizon + down + bob, time)
		}
	}

	/** Send one thing across the picture and round again. */
	private pass(
		frame: Frame,
		[name, speed, start]: Mover,
		base: number,
		time: number,
		standing: Standing = {},
		ahead = 0,
	) {
		const span = frame.width + OFF_SCREEN * 2
		const along = (((start * span + time * speed + ahead) % span) + span) % span
		const left = Math.round(along) - OFF_SCREEN
		frame.stand(this.sprites[name], left, base, { ...standing, flip: speed < 0 })
	}
}
