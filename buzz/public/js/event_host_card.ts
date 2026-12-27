// What a host's card and the phone's "Hosted by" sheet show: short bio, counts, cities and Follow.
// The page carries it as JSON, so opening either asks the server for nothing. Closures rather than
// classes: the event page loads this on every visit, and only local names are minified.

import { PHONE } from "./event_mobile"

const HOVER_DELAY = 150
// How long the pointer may pause on its way to the card
const PAUSE_DELAY = 80
const RETRY_DELAY = 800
const GAP = 8
const ROWS = ".event-aside .hosts"

interface Host {
	bio: string
	events: string
	cities: string
	// Only a community that can be followed has these
	team?: string
	followers: number
	following: boolean
	// What the visitor asked for, shown before the server confirms it
	wanted: boolean
	busy?: boolean
	failed?: boolean
}

interface HostCards {
	is_guest: boolean
	labels: Record<string, string>
	hosts: (Host | null)[]
}

type Follows = ReturnType<typeof hostFollows>
type PageWindow = { frappe?: { csrf_token?: string } }
type Connection = { saveData?: boolean; effectiveType?: string }

function element<K extends keyof HTMLElementTagNameMap>(tag: K, className: string, text = "") {
	return Object.assign(document.createElement(tag), { className, textContent: text })
}

// The new follower count, or null when it could not be saved. Only a lost connection or a server
// error is worth a second try; a refusal would be refused again.
async function sendFollow(team: string, action: string, retry = true): Promise<number | null> {
	const response = await fetch(`/api/v2/method/buzz.api.followers.${action}`, {
		method: "POST",
		headers: {
			"Content-Type": "application/json",
			"X-Frappe-CSRF-Token": (window as PageWindow).frappe?.csrf_token ?? "",
		},
		body: JSON.stringify({ team }),
		keepalive: true,
	}).catch(() => null)
	if (response?.ok) {
		// Anything but our own answer, such as a Wi-Fi sign-in page, was not saved
		const body = await response.json().catch(() => null)
		return body?.data?.follower_count ?? null
	}
	if (!retry || (response && response.status < 500)) return null
	await new Promise((resolve) => setTimeout(resolve, RETRY_DELAY))
	return sendFollow(team, action, false)
}

function hostFollows({ hosts, labels, is_guest }: HostCards, sheet?: DocumentFragment) {
	const paintPlace = (place: ParentNode, host: Host) => {
		const find = (name: string) => place.querySelector(`.host-${name}`) as HTMLElement
		const counts = [host.events]
		const button = find("follow")
		if (button) {
			const { wanted, failed } = host
			const followers = host.followers + Number(wanted) - Number(host.following)
			const label = followers === 1 ? labels.one_follower : labels.followers
			counts.push(
				label.replace("{0}", followers.toLocaleString(document.documentElement.lang || undefined)),
			)
			button.textContent = failed ? labels.retry : wanted ? labels.following : labels.follow
			button.dataset.variant = wanted || failed ? "outline" : "solid"
			button.toggleAttribute("data-failed", Boolean(failed))
			button.setAttribute("aria-label", `${button.textContent}, ${button.dataset.name}`)
			find("status").textContent = failed ? labels.failed : ""
		}
		find("counts").textContent = counts.filter(Boolean).join(" · ")
	}

	// Every place that shows the host: the card, the open sheet, and the sheet still to be opened
	const paint = (index: number) => {
		for (const root of [document, sheet])
			root
				?.querySelectorAll(`[data-host="${index}"]`)
				.forEach((place) => paintPlace(place, hosts[index] as Host))
	}

	const toggle = async (index: number) => {
		const host = hosts[index] as Host
		host.wanted = !host.wanted
		host.failed = false
		paint(index)
		// One request at a time, so quick clicks end on the last choice
		if (host.busy) return
		host.busy = true
		while (host.wanted !== host.following) {
			const { wanted } = host
			const followers = await sendFollow(host.team as string, wanted ? "follow" : "unfollow")
			if (followers !== null) {
				host.following = wanted
				host.followers = followers
			} else {
				host.failed = host.wanted !== host.following
				host.wanted = host.following
			}
			paint(index)
		}
		host.busy = false
	}

	const addDetails = (container: HTMLElement, index: number, name: string) => {
		const host = hosts[index]
		if (!host) return
		container.dataset.host = String(index)
		container.append(
			element("p", "host-bio", host.bio),
			element("p", "host-counts"),
			element("p", "host-cities", host.cities),
		)
		if (host.team) {
			const button = element(is_guest ? "a" : "button", "es-button host-follow")
			button.dataset.name = name
			const next = `${location.pathname}?follow=${encodeURIComponent(host.team)}`
			if (is_guest) button.setAttribute("href", `/b/login?redirect-to=${encodeURIComponent(next)}`)
			else button.setAttribute("type", "button")
			const status = element("span", "host-status")
			status.setAttribute("role", "status")
			container.append(button, status)
		}
		paintPlace(container, host)
	}

	document.addEventListener("click", (event) => {
		const button = (event.target as Element).closest("button.host-follow")
		if (button) toggle(Number(button.closest<HTMLElement>("[data-host]")?.dataset.host))
	})
	return { addDetails, toggle }
}

// The row's own picture, so an open costs no request once it has loaded.
function cardLogo(row: HTMLElement, name: string): HTMLElement {
	const initial = element("span", "host-logo", [...name][0]?.toUpperCase())
	initial.setAttribute("aria-hidden", "true")
	const { connection } = navigator as Navigator & { connection?: Connection }
	const savesData = connection?.saveData || connection?.effectiveType?.endsWith("2g")
	const logo = row.querySelector("img")
	// A complete picture without a size is one that failed to load
	if (!logo || (logo.complete ? !logo.naturalWidth : savesData)) return initial
	const image = Object.assign(new Image(48, 48), { className: "host-logo", alt: "", src: logo.src })
	if (logo.complete) return image
	image.addEventListener("load", () => initial.replaceWith(image))
	return initial
}

// One floating card for all the rows, built the first time it opens.
function mountCard(rows: Map<HTMLElement, number>, { addDetails }: Follows) {
	let card: HTMLElement | undefined
	let active: HTMLElement | undefined
	// Where the pointer left the row for its card
	let exit: PointerEvent | undefined
	let keepClosed = false
	// One timer for open and close: starting either cancels the other
	let timer = 0
	const later = (action: () => void, delay = HOVER_DELAY) => {
		clearTimeout(timer)
		timer = window.setTimeout(action, delay)
	}
	const settle = () => {
		clearTimeout(timer)
		exit = undefined
	}

	const focusInCard = () => active && card?.querySelector(":focus-visible")
	const hasKeyboardFocus = () => active?.matches(":focus-visible") || focusInCard()
	const owns = (target: EventTarget | null) =>
		card?.contains(target as Node) || rows.has((target as Element).closest?.("a") as HTMLElement)

	// Beside the row: on the right where there is room, else on the left
	const place = () => {
		if (!card || !active) return
		const row = active.getBoundingClientRect()
		const { offsetWidth: width, offsetHeight: height } = card
		const right = row.right + GAP
		const fitsRight = right + width + GAP <= document.documentElement.clientWidth
		const header = document.querySelector(".buzz-navbar")?.getBoundingClientRect().bottom ?? 0
		const top = Math.max(
			Math.max(header, 0) + GAP,
			Math.min(row.top - 12, innerHeight - height - GAP),
		)
		card.style.transformOrigin = `${fitsRight ? 0 : 100}% ${row.top + row.height / 2 - top}px`
		card.style.translate = `${Math.round(fitsRight ? right : row.left - GAP - width)}px ${Math.round(top)}px`
	}

	const close = (instant = false) => {
		settle()
		card?.toggleAttribute("data-instant", instant)
		card?.removeAttribute("data-open")
		active?.setAttribute("aria-expanded", "false")
		active = undefined
	}
	const closeSoon = () => later(() => hasKeyboardFocus() || close())

	const build = () => {
		const box = element("div", "host-card")
		box.setAttribute("role", "dialog")
		box.addEventListener("pointerenter", settle)
		box.addEventListener("pointerleave", closeSoon)
		// Straight after the rows, so Tab goes on to whatever follows them
		document.querySelector(`${ROWS} .host-list`)?.after(box)
		return box
	}

	const show = (row: HTMLElement, instant = false) => {
		settle()
		if (row === active || matchMedia(PHONE).matches) return
		card ??= build()
		card.toggleAttribute("data-instant", instant)
		card.toggleAttribute("data-moving", Boolean(active))
		active?.setAttribute("aria-expanded", "false")
		active = row
		row.setAttribute("aria-expanded", "true")
		const name = row.querySelector(".aside-value")?.textContent ?? ""
		const link = element("a", "host-card-name", name)
		link.href = (row as HTMLAnchorElement).href
		card.setAttribute("aria-label", name)
		card.replaceChildren(cardLogo(row, name), link)
		addDetails(card, rows.get(row) as number, name)
		place()
		card.setAttribute("data-open", "")
	}

	for (const row of rows.keys()) {
		row.setAttribute("aria-haspopup", "dialog")
		row.setAttribute("aria-expanded", "false")
		row.addEventListener("pointerenter", (event) => {
			if (event.pointerType === "touch" || exit || focusInCard()) return
			if (active) show(row)
			else later(() => show(row))
		})
		row.addEventListener("pointerleave", (event) => {
			if (row === active) {
				exit = event
				// No move follows when the pointer leaves the window
				later(closeSoon, PAUSE_DELAY)
			} else if (!active) settle()
		})
		row.addEventListener("focus", () => {
			if (!keepClosed && row.matches(":focus-visible")) show(row, true)
		})
	}

	// The way from a row to its card crosses other rows. They are ignored while the pointer stays
	// in the triangle between where it left the row and the near edge of the card.
	document.addEventListener("pointermove", (event) => {
		if (!exit || !card) return
		const row = (event.target as Element).closest<HTMLElement>(`${ROWS} .link-row`)
		if (row && row === active) return settle()
		const arrive = () => {
			settle()
			if (row && rows.has(row)) show(row)
			else closeSoon()
		}
		const box = card.getBoundingClientRect()
		const isRight = box.left >= exit.clientX
		// Starts a little behind the exit, so an unsteady path still counts
		const start = exit.clientX + (isRight ? -12 : 12)
		const progress = (event.clientX - start) / ((isRight ? box.left : box.right) - start)
		const exitY = exit.clientY
		const edgeAt = (edge: number) => exitY + (edge - exitY) * progress
		const onPath =
			progress > 0 && event.clientY >= edgeAt(box.top) && event.clientY <= edgeAt(box.bottom)
		if (onPath) later(arrive, PAUSE_DELAY)
		else arrive()
	})

	// The card comes after the rows in the page, so Tab between a row and its card is joined up here.
	document.addEventListener("keydown", (event) => {
		if (!active || !card) return
		const row = active
		const focused = document.activeElement
		if (event.key === "Escape") {
			const wasInside = card.contains(focused)
			close(true)
			keepClosed = true
			if (wasInside) row.focus({ preventScroll: true })
			keepClosed = false
		}
		if (event.key !== "Tab") return
		const order = [...rows.keys()]
		const stops = [row, ...card.querySelectorAll<HTMLElement>("a, button")]
		const position = stops.indexOf(focused as HTMLElement)
		if (position < 0 || (event.shiftKey && !position)) return
		const target = event.shiftKey
			? stops[position - 1]
			: (stops[position + 1] ?? order[order.indexOf(row) + 1])
		// Focus may leave the page here, which fires no focusin
		if (!target) return void setTimeout(() => owns(document.activeElement) || close(true))
		event.preventDefault()
		target.focus()
	})
	document.addEventListener("focusin", (event) => owns(event.target) || close(true))
	document.addEventListener("pointerdown", (event) => owns(event.target) || close())
	// Tabbing to a row can scroll it into view, and then the card stays with it
	const follow = () => {
		const row = active?.getBoundingClientRect()
		const visible = row && row.bottom > 0 && row.top < innerHeight
		if (focusInCard() || (visible && hasKeyboardFocus())) place()
		else close()
	}
	addEventListener("scroll", follow, { passive: true })
	addEventListener("resize", () => close(true))
}

// A signed-out visitor who chose Follow comes back from login with ?follow=<team>.
function followAfterLogin({ hosts, is_guest }: HostCards, { toggle }: Follows, items: Element[]) {
	const url = new URL(location.href)
	const team = url.searchParams.get("follow")
	if (!team) return
	url.searchParams.delete("follow")
	history.replaceState(history.state, "", url)
	const index = hosts.findIndex((host) => host?.team === team)
	if (index < 0 || is_guest) return
	if (!hosts[index]?.following) toggle(index)
	// Opens the card, or the sheet on a phone, to show it
	const row = items[index].querySelector("a")
	if (matchMedia(PHONE).matches) row?.click()
	else row?.focus()
}

export function mountHostCards() {
	const script = document.querySelector("[data-host-cards]")
	if (!script) return
	const data = JSON.parse(script.textContent || "") as HostCards
	for (const host of data.hosts) if (host) host.wanted = host.following
	const sheet = document.querySelector<HTMLTemplateElement>('template[data-sheet="hosts"]')?.content
	const follows = hostFollows(data, sheet)
	sheet?.querySelectorAll("li").forEach((item, index) => {
		follows.addDetails(item, index, item.querySelector(".sheet-host-name")?.textContent ?? "")
	})
	const items = [...document.querySelectorAll(`${ROWS} li`)]
	const rows = new Map<HTMLElement, number>()
	items.forEach((item, index) => {
		if (data.hosts[index]) rows.set(item.querySelector("a") as HTMLElement, index)
	})
	mountCard(rows, follows)
	followAfterLogin(data, follows, items)
}
