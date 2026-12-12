import assert from "node:assert/strict"
import { test } from "node:test"

import { applyStatusFilter, canLoadMore, mergePageRows } from "./pagedList.ts"

test("mergePageRows replaces on first page and appends deduped rows afterwards", () => {
	const existing = [
		{ name: "row-1", label: "One" },
		{ name: "row-2", label: "Two" },
	]
	const refreshed = [{ name: "row-3", label: "Three" }]
	assert.deepEqual(mergePageRows(existing, refreshed, 0), refreshed)

	const nextPage = [
		{ name: "row-2", label: "Two duplicate" },
		{ name: "row-4", label: "Four" },
	]
	assert.deepEqual(mergePageRows(existing, nextPage, 2), [
		{ name: "row-1", label: "One" },
		{ name: "row-2", label: "Two" },
		{ name: "row-4", label: "Four" },
	])
})

test("applyStatusFilter updates matching row or drops rows excluded by the active filter", () => {
	const rows = [
		{ name: "p-1", status: "Pending" },
		{ name: "p-2", status: "Pending" },
	]

	assert.deepEqual(applyStatusFilter(rows, "p-1", "Accepted", true), [
		{ name: "p-1", status: "Accepted" },
		{ name: "p-2", status: "Pending" },
	])

	assert.deepEqual(applyStatusFilter(rows, "p-1", "Rejected", false), [
		{ name: "p-2", status: "Pending" },
	])

	assert.deepEqual(applyStatusFilter(rows, "missing", "Accepted", true), rows)
})

test("canLoadMore checks loading, next page availability, and optional error guard", () => {
	assert.equal(canLoadMore(false, false, true, false), true)
	assert.equal(canLoadMore(true, false, true, false), false)
	assert.equal(canLoadMore(false, false, false, false), false)
	assert.equal(canLoadMore(false, true, true, false), true)
	assert.equal(canLoadMore(false, true, true, true), false)
})
