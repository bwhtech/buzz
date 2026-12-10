<script setup lang="ts">
import { type Background, mountBackground } from "@public/js/backgrounds/catalog"
import {
	FONT_STACKS,
	type ModeColours,
	type TypographyRow,
	fontsUrl,
} from "@public/js/backgrounds/palettes"
import {
	applyReadability,
	cellsUnder,
	chooseReadability,
	clearReadability,
	startingOpacity,
} from "@public/js/backgrounds/readability"
import { type Colours, RESTYLE_PAUSE_MS } from "@public/js/backgrounds/runtime"
import { bannerPattern } from "@public/js/event_banner"
import { useDebounceFn, useEventListener, useResizeObserver } from "@vueuse/core"
import DOMPurify from "dompurify"
import { dayjs } from "frappe-ui"
import { computed, onBeforeUnmount, ref, shallowRef, useTemplateRef, watch, watchEffect } from "vue"

import type { DesignEvent, ThemeToken } from "@/data/design"
import { userResource } from "@/data/user"

import type { DesignDraft } from "./useEventDesign"

import previewStyles from "./preview.css?url"

const props = defineProps<{
	event: DesignEvent
	draft: DesignDraft
	tokens: ThemeToken[]
	colours: ModeColours
	stageColours: Colours
	typography: TypographyRow[]
	reducedMotion: boolean
	/** Pixels of the frame's top that an overlaid toolbar covers; the page starts below them. */
	insetTop?: number
}>()

const SAMPLE_COLUMNS = 16
const SAMPLE_ROWS = 10
const MEASURE_DELAY = 380
const SRCDOC = `<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><link rel="stylesheet" href="${previewStyles}"><link rel="stylesheet" href="/assets/buzz/islands/icons.css"><style data-theme></style></head><body></body></html>`

const frame = useTemplateRef<HTMLIFrameElement>("frame")
const stage = useTemplateRef<HTMLElement>("stage")
const frameDocument = shallowRef<Document | null>(null)
const frameWindow = computed(() => frameDocument.value?.defaultView ?? null)
let background: Background | null = null
let opacity = 1
let measureTimer = 0

const mode = computed(() => props.draft.color_scheme)

/** Every restyle (mode, colour, font, look) holds the art still until edits stop, so the restyle gets the frames. */
const isRestyling = ref(false)
const settle = useDebounceFn(() => (isRestyling.value = false), RESTYLE_PAUSE_MS)
function holdStill() {
	isRestyling.value = true
	settle()
}
watch(isRestyling, (paused) => background?.update({ paused }))
const isPlain = computed(() => props.draft.family === "minimal")

function tokenValue(row: ThemeToken) {
	if (row.type === "Font") return FONT_STACKS[row.value] ?? row.value
	if (row.type === "Color" && row.dark_value) return `light-dark(${row.value}, ${row.dark_value})`
	return row.value
}

/** typography.py's typography_declarations, for the draft's rows. */
function typographyDeclarations(row: TypographyRow) {
	const role = row.role.toLowerCase()
	const values: Record<string, string> = {
		family: FONT_STACKS[row.font_family] ?? "",
		weight: row.font_weight,
		style: row.font_style,
		size: row.font_size,
		tracking: row.letter_spacing,
		leading: row.line_height,
		transform: row.text_transform,
	}
	return Object.entries(values)
		.filter(([, value]) => value)
		.map(([key, value]) => `--type-${role}-${key}: ${value};`)
}

const themeCss = computed(() => {
	const declarations = [
		...props.tokens.map((row) => `--${row.token}: ${tokenValue(row)};`),
		...props.typography.flatMap(typographyDeclarations),
	]
	return `:root { ${declarations.join(" ")} } :root[data-mode=dark] { color-scheme: dark; } :root[data-mode=light] { color-scheme: light; }`
})

const fontsHref = computed(() => fontsUrl(props.typography.map((row) => row.font_family)))

function syncDocument(doc: Document) {
	const root = doc.documentElement
	root.dataset.mode = mode.value
	root.toggleAttribute("data-bg-active", !isPlain.value)
	root.toggleAttribute("data-reduced-motion", props.reducedMotion)
	root.style.setProperty("--preview-inset", `${props.insetTop ?? 0}px`)
	doc.querySelector("style[data-theme]")!.textContent = themeCss.value
}

function syncFonts(doc: Document, href: string | null) {
	doc.querySelector("link[data-fonts]")?.remove()
	if (href) {
		const link = Object.assign(doc.createElement("link"), { rel: "stylesheet", href })
		link.dataset.fonts = ""
		doc.head.append(link)
	}
	doc.fonts.ready.then(() => {
		background?.update({})
		scheduleMeasure()
	})
}

/** Back to the family's starting opacity and the theme's own inks, before measuring again. */
function resetReadability() {
	const root = frameDocument.value?.documentElement
	if (!root) return
	opacity = isPlain.value ? 1 : startingOpacity(props.draft.family)
	clearReadability(root)
	root.style.setProperty("--bg-opacity", String(opacity))
}

function mountStage() {
	if (!stage.value) return
	background?.destroy({ fade: true })
	background = mountBackground(stage.value, props.draft.family, props.draft.style, {
		colors: props.stageColours,
		mode: mode.value,
		reducedMotion: props.reducedMotion,
		// Pointer events inside the frame never reach this window, so the stage stays still.
		interactive: false,
		seed: props.event.title,
		paused: isRestyling.value,
	})
}

function measure() {
	const doc = frameDocument.value
	const view = frameWindow.value
	const content = doc?.querySelector(".event-content")
	if (!background || !doc || !view || !content) return
	// cellsUnder maps the samples over this window; scale the frame's box onto it.
	const box = content.getBoundingClientRect()
	const scaleX = innerWidth / view.innerWidth
	const scaleY = innerHeight / view.innerHeight
	const cells = cellsUnder(
		background.sampleColours(SAMPLE_COLUMNS, SAMPLE_ROWS),
		SAMPLE_COLUMNS,
		SAMPLE_ROWS,
		new DOMRect(box.x * scaleX, box.y * scaleY, box.width * scaleX, box.height * scaleY),
	)
	if (!cells.length) return
	const ink = (token: keyof ModeColours) => props.colours[token][mode.value]
	const inks = {
		pageBg: ink("page-bg"),
		title: ink("ink-title"),
		strong: ink("ink-strong"),
		body: ink("ink-body"),
		muted: ink("ink-muted"),
	}
	const readability = chooseReadability(cells, inks, mode.value, props.draft.family, opacity)
	opacity = readability.opacity
	applyReadability(doc.documentElement, readability)
}

function scheduleMeasure() {
	clearTimeout(measureTimer)
	measureTimer = window.setTimeout(measure, MEASURE_DELAY)
}

function onLoad() {
	const doc = frame.value?.contentDocument
	if (!doc) return
	syncDocument(doc)
	frameDocument.value = doc
}

// The stage mounts once the teleported page is in the frame.
watch(stage, (element) => {
	if (!element || !frameDocument.value) return
	resetReadability()
	mountStage()
	syncFonts(frameDocument.value, fontsHref.value)
})

watchEffect(() => frameDocument.value && syncDocument(frameDocument.value))

watch(fontsHref, (href) => {
	holdStill()
	if (frameDocument.value) syncFonts(frameDocument.value, href)
})

watch(
	() => [props.draft.family, props.draft.style],
	() => {
		holdStill()
		resetReadability()
		mountStage()
		scheduleMeasure()
	},
)

watch(
	() => [props.stageColours, mode.value, props.reducedMotion] as const,
	([colors, nextMode, reducedMotion], [previousColors, previousMode]) => {
		const isRecoloured = colors !== previousColors || nextMode !== previousMode
		if (isRecoloured) {
			holdStill()
			resetReadability()
		}
		background?.update({ colors, mode: nextMode, reducedMotion, crossfade: isRecoloured })
		scheduleMeasure()
	},
)

useResizeObserver(frame, () => {
	background?.update({})
	scheduleMeasure()
})
useEventListener(frameWindow, "scroll", scheduleMeasure, { passive: true })

onBeforeUnmount(() => {
	clearTimeout(measureTimer)
	background?.destroy()
	background = null
})

const start = computed(() => (props.event.start_date ? dayjs(props.event.start_date) : null))
const fullDate = computed(
	() => start.value?.format("dddd, MMMM D, YYYY") ?? __("Date to be announced"),
)
const time = (value: string) => dayjs(`2000-01-01 ${value}`).format("h:mm A")
const startTime = computed(() => time(props.event.start_time || "9:00:00"))
const timeRange = computed(() => {
	const { start_time, end_time, time_zone } = props.event
	if (!start_time) return ""
	const range = end_time ? `${time(start_time)} – ${time(end_time)}` : time(start_time)
	return time_zone ? `${range} ${time_zone}` : range
})
const user = computed(() => userResource.data)
const navLinks = computed(() =>
	(user.value?.navbar.links ?? []).filter((link) => link.url || link.child_items.length),
)

/** The public page's pattern for an event with no banner, in its theme tokens. */
const defaultBanner = computed(() =>
	bannerPattern(props.event.title || "Untitled", {
		line: "var(--border)",
		surface: "var(--surface)",
	}),
)

const about = computed(() => DOMPurify.sanitize(props.event.about ?? ""))
</script>

<template>
	<div class="flex">
		<iframe
			ref="frame"
			class="w-full bg-surface-base"
			:srcdoc="SRCDOC"
			:title="__('Event page preview')"
			@load="onLoad"
		/>
		<Teleport v-if="frameDocument" :to="frameDocument.body">
			<div ref="stage" class="buzz-stage-root" aria-hidden="true" />
			<!-- buzz_navbar.html's desktop markup; a picture of the site header, so inert. -->
			<header v-if="user" class="buzz-navbar" inert>
				<div class="buzz-navbar-start">
					<span class="buzz-navbar-brand">
						<span v-if="user.brand.is_default" class="buzz-navbar-default-logo" />
						<template v-else>
							<img data-logo-mode="light" :src="user.brand.logo" :alt="user.brand.name" />
							<img
								data-logo-mode="dark"
								:src="user.brand.logo_dark || user.brand.logo"
								:alt="user.brand.name"
							/>
						</template>
					</span>
					<nav class="buzz-navbar-links">
						<span
							v-for="link in navLinks.filter((link) => !link.right)"
							:key="link.label"
							class="buzz-navbar-button"
						>
							{{ link.label }}
						</span>
					</nav>
				</div>
				<div class="buzz-navbar-end">
					<nav class="buzz-navbar-links">
						<span
							v-for="link in navLinks.filter((link) => link.right)"
							:key="link.label"
							class="buzz-navbar-button"
						>
							{{ link.label }}
						</span>
					</nav>
					<span
						v-if="user.navbar.call_to_action && user.navbar.call_to_action_url"
						class="buzz-navbar-button"
						data-variant="solid"
					>
						{{ user.navbar.call_to_action }}
					</span>
					<span class="buzz-navbar-button" data-icon-only data-mode-toggle>
						<svg class="buzz-navbar-icon-sun" viewBox="0 0 24 24" aria-hidden="true">
							<circle cx="12" cy="12" r="4" />
							<path
								d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M6.34 17.66l-1.41 1.41M19.07 4.93l-1.41 1.41"
							/>
						</svg>
						<svg class="buzz-navbar-icon-moon" viewBox="0 0 24 24" aria-hidden="true">
							<path d="M12 3a6 6 0 0 0 9 9 9 9 0 1 1-9-9Z" />
						</svg>
					</span>
					<span v-if="user.is_logged_in" class="buzz-navbar-account">
						<img v-if="user.user_image" class="buzz-navbar-avatar" :src="user.user_image" alt="" />
						<span v-else class="buzz-navbar-avatar">
							{{ (user.full_name || user.name || "").slice(0, 1).toUpperCase() }}
						</span>
					</span>
				</div>
			</header>
			<main class="event-content event-layout">
				<div class="event-banner-frame">
					<img v-if="event.banner_image" class="event-banner" :src="event.banner_image" alt="" />
					<div v-else class="event-banner" :style="{ backgroundImage: defaultBanner }" />
				</div>

				<div class="event-intro">
					<div class="event-heading">
						<h1 class="event-title">{{ event.title }}</h1>
					</div>
					<div class="event-facts">
						<div class="event-fact">
							<span class="fact-tile date-tile" aria-hidden="true">
								<span class="date-tile-month">{{ start?.format("MMM") ?? __("TBA") }}</span>
								<span class="date-tile-day">{{ start?.format("D") ?? "–" }}</span>
							</span>
							<span class="fact-text">
								<span class="fact-primary">{{ fullDate }}</span>
								<span v-if="timeRange" class="fact-secondary">{{ timeRange }}</span>
							</span>
						</div>
					</div>
				</div>

				<div class="event-main">
					<input id="tab-about" class="tab-input" type="radio" name="tab" checked />
					<input id="tab-schedule" class="tab-input" type="radio" name="tab" />
					<nav class="tabs">
						<label class="tab" for="tab-about">{{ __("About") }}</label>
						<label class="tab" for="tab-schedule">{{ __("Schedule") }}</label>
					</nav>
					<section id="panel-about" class="section tab-panel">
						<h2 class="section-title">{{ __("About") }}</h2>
						<div v-if="about" class="prose" v-html="about" />
						<p v-else class="empty-state">{{ __("No details about this event yet.") }}</p>
					</section>
					<section id="panel-schedule" class="section tab-panel">
						<h2 class="section-title">{{ __("Schedule") }}</h2>
						<div class="schedule">
							<div class="schedule-slot">
								<div class="schedule-slot-time">
									<span class="schedule-start">{{ startTime }}</span>
								</div>
								<div class="schedule-items">
									<div class="schedule-card">
										<div class="schedule-summary">
											<strong>{{ __("Opening session") }}</strong>
											<span class="schedule-meta">{{ __("Main hall") }}</span>
										</div>
									</div>
								</div>
							</div>
						</div>
					</section>
				</div>

				<aside class="event-aside">
					<div class="side-cards">
						<section class="side-card ticket-card" data-state="open">
							<div class="side-card-head">
								<span class="side-card-icon">
									<svg class="icon" viewBox="0 0 24 24" aria-hidden="true">
										<path
											d="M2 9a3 3 0 0 1 0 6v2a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-2a3 3 0 0 1 0-6V7a2 2 0 0 0-2-2H4a2 2 0 0 0-2 2Z"
										/>
										<path d="M13 5v2M13 17v2M13 11v2" />
									</svg>
								</span>
								<h2 class="side-card-title"><span>{{ __("Registration open") }}</span></h2>
								<p class="side-card-subtitle">{{ __("Reserve your spot") }}</p>
							</div>
							<div class="side-card-body">
								<span class="es-button side-card-action" data-variant="solid" data-size="md">
									{{ __("Register") }}
								</span>
							</div>
						</section>
					</div>
					<section class="aside-block">
						<div class="date-row">
							<span v-if="start" class="date-badge" aria-hidden="true">
								<span class="date-badge-month">{{ start.format("MMM") }}</span>
								<span class="date-badge-day">{{ start.format("D") }}</span>
							</span>
							<div>
								<p class="aside-value">{{ fullDate }}</p>
								<p v-if="timeRange" class="aside-note">{{ timeRange }}</p>
							</div>
						</div>
					</section>
				</aside>
			</main>
		</Teleport>
	</div>
</template>
