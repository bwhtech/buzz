import type { Ref } from "vue"

import { type Condition, matchesStatusConditions } from "@/components/common/filters"
import type { ListOrder } from "@/composables/useListQuery"
import { usePagedList } from "@/composables/usePagedList"
import type { EventProposals, ProposalListItem } from "@/types"
import { applyStatusFilter } from "@/utils/pagedList"

export const PROPOSALS_PAGE_SIZE = 20

/**
 * One event's talk proposals, fetched a page at a time.
 *
 * Search, filters and sort live on the server, so the browser only ever holds the
 * pages it has walked down to. A page appends; a change of any control starts over.
 *
 * The controls are owned by the caller, so they can live in the query string and a
 * filtered pipeline survives a reload.
 */
export function useEventProposals(
	event: string,
	search: Ref<string>,
	order: Ref<ListOrder>,
	conditions: Ref<Condition[]>,
) {
	const {
		items: proposals,
		page,
		loadMore,
		fetchOneFor,
		loadingFirstPage,
		loadingMore,
	} = usePagedList<EventProposals, ProposalListItem>({
		url: "/api/v2/method/buzz.api.proposals.get_event_proposals",
		pageSize: PROPOSALS_PAGE_SIZE,
		search,
		extraResetSources: [order, conditions],
		params: ({ start, limit, search: term }) => ({
			event,
			search: term,
			// Comma-joined, the shape the query string already holds them in.
			filters: JSON.stringify(conditions.value),
			order: order.value,
			start,
			limit,
		}),
		selectRows: (data) => data.proposals,
		clearOnReset: true,
		advanceBy: "length",
	})

	const fetchOne = (name: string) => fetchOneFor(event, name)

	// Patched in place: past the first page a refetch would discard the changed row as a duplicate.
	const applyStatus = (name: string, status: string) => {
		proposals.value = applyStatusFilter(
			proposals.value,
			name,
			status,
			matchesStatusConditions(conditions.value, status),
		)
	}

	return {
		proposals,
		fetchOne,
		applyStatus,
		loadMore,
		page,
		loadingFirstPage,
		loadingMore,
	}
}
