import { dayjs } from "frappe-ui"
import { type MaybeRefOrGetter, computed, toValue } from "vue"

/**
 * An event's days, oldest first, and a day's name relative to them: "Today", "Day 2",
 * "Event day" for a one-day event, or "Outside the event".
 */
export function useEventDays(
	startDate: MaybeRefOrGetter<string | null | undefined>,
	endDate: MaybeRefOrGetter<string | null | undefined>,
) {
	const days = computed(() => {
		const start = toValue(startDate)
		if (!start) return []
		const last = dayjs(toValue(endDate) || start)
		const list: string[] = []
		for (let day = dayjs(start); !day.isAfter(last, "day"); day = day.add(1, "day"))
			list.push(day.format("YYYY-MM-DD"))
		return list
	})

	function dayName(date: string) {
		const index = days.value.indexOf(date)
		if (dayjs(date).isToday()) return __("Today")
		if (index < 0) return __("Outside the event")
		return days.value.length > 1 ? __("Day {0}", [index + 1]) : __("Event day")
	}

	const dayLabel = (date: string) => `${dayName(date)} · ${dayjs(date).format("ddd D MMM")}`

	return { days, dayName, dayLabel }
}
