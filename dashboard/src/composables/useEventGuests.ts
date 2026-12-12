import { type Ref, ref } from "vue"

import type { Condition } from "@/components/common/filters"
import type { ListOrder } from "@/composables/useListQuery"
import { usePagedList } from "@/composables/usePagedList"
import type { EventGuest, EventGuests } from "@/types"

export const GUESTS_PAGE_SIZE = 20

/**
 * One event's guest list, fetched a page at a time.
 *
 * Search, filters and sort live on the server: the browser only ever holds the pages it has
 * walked down to, so a five-hundred-guest event costs the same first paint as a five.
 * A page appends; a change of search or order starts the list over.
 *
 * Both controls are owned by the caller, so they can live in the query string and a
 * filtered list survives a reload.
 */
export function useEventGuests(
	event: string,
	search: Ref<string>,
	order: Ref<ListOrder>,
	conditions: Ref<Condition[]>,
	// The check-in page reads the same list through its own, stricter endpoint, narrowed to
	// who has or has not arrived ("1" / "0", empty for everyone).
	{
		url = "/api/v2/method/buzz.api.events.get_event_guests",
		checkedIn = ref(""),
		zone = ref(""),
	}: { url?: string; checkedIn?: Ref<string>; zone?: Ref<string> } = {},
) {
	const {
		items: guests,
		page,
		loadMore,
		fetchOneFor,
		loadingFirstPage,
		loadingMore,
		searchPending,
	} = usePagedList<EventGuests, EventGuest>({
		url,
		pageSize: GUESTS_PAGE_SIZE,
		search,
		extraResetSources: [order, conditions, checkedIn, zone],
		params: ({ start, limit, search: term }) => ({
			event,
			search: term,
			// Comma-joined, the shape the query string already holds them in.
			filters: JSON.stringify(conditions.value),
			order: order.value,
			start,
			limit,
			checked_in: checkedIn.value,
			...(zone.value && { zone: zone.value }),
		}),
		selectRows: (data) => data.guests,
	})

	// One ticket by name, through the same permission check, for a link to a row not loaded.
	const fetchOne = (name: string) => fetchOneFor(event, name)

	// After a change made from the drawer, so the row updates without reloading the pages.
	const refreshOne = async (name: string) => {
		const fresh = await fetchOne(name)
		const index = guests.value.findIndex((guest) => guest.name === name)
		if (fresh && index >= 0) guests.value[index] = fresh
	}

	return {
		guests,
		fetchOne,
		refreshOne,
		loadMore,
		page,
		loadingFirstPage,
		loadingMore,
		searchPending,
	}
}
