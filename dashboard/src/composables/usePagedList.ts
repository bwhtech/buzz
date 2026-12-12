import { refDebounced } from "@vueuse/core"
import { useCall } from "frappe-ui"
import { computed, type Ref, ref, type WatchSource, watch } from "vue"

import { canLoadMore, mergePageRows } from "@/utils/pagedList"

export interface PagedListOptions<
	TPage extends { has_next_page?: boolean },
	TItem extends { name: string },
> {
	url: string
	pageSize: number
	search: Ref<string>
	extraResetSources?: WatchSource[]
	params: (state: {
		start: number
		limit: number
		search: string
	}) => Record<string, string | number>
	selectRows: (data: TPage) => TItem[]
	clearOnReset?: boolean
	advanceBy?: "pageSize" | "length"
	stopOnError?: boolean
}

/** Shared infinite-scroll state, debounced search reset, and single-record lookup for event lists. */
export function usePagedList<
	TPage extends { has_next_page?: boolean },
	TItem extends { name: string },
>(options: PagedListOptions<TPage, TItem>) {
	const debouncedSearch = refDebounced(options.search, 300)
	const start = ref(0)
	const items = ref<TItem[]>([]) as Ref<TItem[]>

	const page = useCall<TPage, Record<string, string | number>>({
		url: options.url,
		params: () =>
			options.params({
				start: start.value,
				limit: options.pageSize,
				search: debouncedSearch.value.trim(),
			}),
		refetch: true,
		onSuccess: (data) => {
			items.value = mergePageRows(items.value, options.selectRows(data), start.value)
		},
	})

	// Sync, so the offset is back at zero before useCall rebuilds the URL for the new controls.
	watch(
		[debouncedSearch, ...(options.extraResetSources ?? [])],
		() => {
			start.value = 0
			if (options.clearOnReset) items.value = []
		},
		{ flush: "sync" },
	)

	const loadMore = () => {
		if (
			!canLoadMore(
				page.loading,
				Boolean(page.error),
				page.data?.has_next_page,
				Boolean(options.stopOnError),
			)
		)
			return
		start.value =
			options.advanceBy === "length" ? items.value.length : start.value + options.pageSize
	}

	const reload = () => {
		if (start.value === 0) page.reload()
		else start.value = 0
	}

	const lookup = useCall<TPage, Record<string, string | number>>({
		url: options.url,
		immediate: false,
	})
	const fetchOneFor = async (event: string, name: string): Promise<TItem | null> => {
		const data = await lookup.submit({ event, name, limit: 1 })
		return data ? (options.selectRows(data)[0] ?? null) : null
	}

	return {
		items,
		page,
		loadMore,
		reload,
		fetchOneFor,
		loadingFirstPage: computed(() => page.loading && start.value === 0),
		loadingMore: computed(() => page.loading && start.value > 0),
		searchPending: computed(() => options.search.value.trim() !== debouncedSearch.value.trim()),
	}
}
