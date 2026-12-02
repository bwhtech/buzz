import { call } from "frappe-ui"

type Page = { has_next_page?: boolean }

// A paged list walked whole, a hundred rows at a time, until the server says there is
// no next page. For exports, which need every row the list would show.
export async function fetchAllPages<Row, Result extends Page>(
	method: string,
	params: Record<string, unknown>,
	rowsOf: (page: Result) => Row[],
): Promise<Row[]> {
	const all: Row[] = []
	for (let start = 0; ; start += 100) {
		const page: Result = await call(method, { ...params, start, limit: 100 })
		all.push(...rowsOf(page))
		if (!page.has_next_page) return all
	}
}
