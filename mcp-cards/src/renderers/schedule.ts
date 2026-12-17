import { type Json } from "../shared/bridge"
import { caption, footer, h, item, list, mount, span, status } from "../shared/dom"
import { formatDate, formatTimeRange, plural } from "../shared/format"

function itemRow(entry: Json): HTMLElement {
	const meta = [
		entry.all_tracks ? "All tracks" : entry.track_title,
		entry.type,
		...(entry.speakers ?? []),
	]
		.filter(Boolean)
		.join(" · ")
	return item(
		[span("strong", entry.title), meta && span("muted", ` · ${meta}`)],
		span("num soft", formatTimeRange(entry.start_time, entry.end_time)),
	)
}

function dayGroup(day: Json, entries: Json[]): HTMLElement[] {
	const heading = day.label ? `${day.label} · ${formatDate(day.date)}` : formatDate(day.date)
	const block = list(entries.map(itemRow))
	if (!block) return []
	return [h("div", { class: "muted", style: "font-size:12px;font-weight:600" }, heading), block]
}

export function renderSchedule(data: Json) {
	const items: Json[] = data.items ?? []
	const days: Json[] = data.days ?? []
	const scheduledTalks = new Set(items.map((entry) => entry.talk).filter(Boolean))
	const unscheduled = (data.talks ?? []).filter(
		(talk: Json) => !scheduledTalks.has(talk.name),
	).length
	const byDate = new Map<string, Json[]>()
	for (const entry of items) {
		const group = byDate.get(entry.date) ?? []
		group.push(entry)
		byDate.set(entry.date, group)
	}
	const sections = days.flatMap((day) => dayGroup(day, byDate.get(day.date) ?? []))
	const emptyNote = unscheduled
		? `No schedule items yet · ${plural(unscheduled, "accepted talk")} unscheduled.`
		: "No schedule items yet."
	const tailNote = unscheduled ? `${plural(unscheduled, "accepted talk")} unscheduled` : ""
	const badge = h(
		"span",
		{},
		status(data.is_published ? "Published" : "Draft", data.is_published ? "ok" : "muted"),
		span("num", ` · ${plural(items.length, "session")}`),
	)
	mount(
		caption(["Schedule", data.event_title].filter(Boolean).join(" · "), badge),
		...(sections.length ? sections : [footer(emptyNote)]),
		sections.length && tailNote ? footer(tailNote) : null,
	)
}
