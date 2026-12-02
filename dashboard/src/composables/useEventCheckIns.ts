import { refDebounced } from "@vueuse/core"
import { useCall } from "frappe-ui"
import { computed, type Ref, ref, watch } from "vue"

import type { Condition } from "@/components/common/filters"
import type { EventCheckIn, EventCheckIns } from "@/types"

export const CHECK_INS_PAGE_SIZE = 50

/**
 * An event's scans, newest first, a page at a time. A page appends; a change of filters, day
 * or search starts the list over.
 */
export function useEventCheckIns(
	event: string,
	{
		conditions,
		date,
		search,
	}: { conditions: Ref<Condition[]>; date: Ref<string>; search: Ref<string> },
) {
	const debouncedSearch = refDebounced(search, 300)
	const start = ref(0)
	const checkIns = ref<EventCheckIn[]>([])

	const page = useCall<EventCheckIns, Record<string, string | number>>({
		url: "/api/v2/method/buzz.api.events.get_event_check_ins",
		params: () => ({
			event,
			start: start.value,
			limit: CHECK_INS_PAGE_SIZE,
			filters: JSON.stringify(conditions.value),
			...(date.value && { date: date.value }),
			...(debouncedSearch.value.trim() && { search: debouncedSearch.value.trim() }),
		}),
		refetch: true,
		onSuccess: (data) => {
			if (start.value === 0) {
				checkIns.value = data.check_ins
				return
			}
			// New scans shift the offset, so the row on a page boundary can arrive twice.
			const seen = new Set(checkIns.value.map((row) => row.name))
			checkIns.value = [...checkIns.value, ...data.check_ins.filter((row) => !seen.has(row.name))]
		},
	})

	// Sync, so the offset is back at zero before useCall rebuilds the URL.
	watch([conditions, date, debouncedSearch], () => (start.value = 0), { flush: "sync" })

	const loadMore = () => {
		// A failed page stops here: the foot stays in view and would step past it otherwise.
		if (page.loading || page.error || !page.data?.has_next_page) return
		start.value += CHECK_INS_PAGE_SIZE
	}

	const reload = () => {
		if (start.value === 0) page.reload()
		else start.value = 0
	}

	return {
		checkIns,
		page,
		loadMore,
		reload,
		loadingFirstPage: computed(() => page.loading && start.value === 0),
		loadingMore: computed(() => page.loading && start.value > 0),
	}
}
