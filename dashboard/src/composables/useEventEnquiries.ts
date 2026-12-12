import type { Ref } from "vue"

import { type Condition, matchesStatusConditions } from "@/components/common/filters"
import type { ListOrder } from "@/composables/useListQuery"
import { usePagedList } from "@/composables/usePagedList"
import type { EventEnquiries, EventEnquiryItem } from "@/types"
import { applyStatusFilter } from "@/utils/pagedList"

const PAGE_SIZE = 20

/**
 * One event's sponsorship enquiries, a page at a time, the way useEventProposals walks talks.
 * Search, filters and sort run on the server; a change of any control starts over.
 */
export function useEventEnquiries(
	event: string,
	search: Ref<string>,
	order: Ref<ListOrder>,
	conditions: Ref<Condition[]>,
) {
	const {
		items: enquiries,
		page,
		loadMore,
		loadingFirstPage,
		loadingMore,
	} = usePagedList<EventEnquiries, EventEnquiryItem>({
		url: "/api/v2/method/buzz.api.sponsorships.get_event_sponsorship_enquiries",
		pageSize: PAGE_SIZE,
		search,
		extraResetSources: [order, conditions],
		params: ({ start, limit, search: term }) => ({
			event,
			search: term,
			filters: JSON.stringify(conditions.value),
			order: order.value,
			start,
			limit,
		}),
		selectRows: (data) => data.enquiries,
		clearOnReset: true,
		advanceBy: "length",
	})

	// Patched in place: past the first page a refetch would drop the changed row as a duplicate.
	const applyStatus = (name: string, status: string) => {
		enquiries.value = applyStatusFilter(
			enquiries.value,
			name,
			status,
			matchesStatusConditions(conditions.value, status),
		)
	}

	return {
		enquiries,
		applyStatus,
		loadMore,
		page,
		loadingFirstPage,
		loadingMore,
	}
}
