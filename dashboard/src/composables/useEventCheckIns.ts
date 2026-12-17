import type { Ref } from "vue"

import type { Condition } from "@/components/common/filters"
import { usePagedList } from "@/composables/usePagedList"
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
	const {
		items: checkIns,
		page,
		loadMore,
		reload,
		loadingFirstPage,
		loadingMore,
	} = usePagedList<EventCheckIns, EventCheckIn>({
		url: "/api/v2/method/buzz.api.events.get_event_check_ins",
		pageSize: CHECK_INS_PAGE_SIZE,
		search,
		extraResetSources: [conditions, date],
		params: ({ start, limit, search: term }) => ({
			event,
			start,
			limit,
			filters: JSON.stringify(conditions.value),
			...(date.value && { date: date.value }),
			...(term && { search: term }),
		}),
		selectRows: (data) => data.check_ins,
		stopOnError: true,
	})

	return {
		checkIns,
		page,
		loadMore,
		reload,
		loadingFirstPage,
		loadingMore,
	}
}
