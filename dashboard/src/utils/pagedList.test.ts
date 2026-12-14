import assert from "node:assert/strict"
import { test } from "node:test"

import {
	applyStatusFilter,
	canLoadMore,
	mergePageRows,
	nextOffsetAfterPage,
	nextOffsetAfterRemoval,
} from "./pagedList.ts"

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

test("nextOffsetAfterPage advances by received count or falls back to pageSize when empty", () => {
	assert.equal(nextOffsetAfterPage(0, 20, 20), 20)
	assert.equal(nextOffsetAfterPage(20, 7, 20), 27)
	assert.equal(nextOffsetAfterPage(20, 0, 20), 40)
})

test("nextOffsetAfterRemoval decrements by removed count and clamps at zero", () => {
	assert.equal(nextOffsetAfterRemoval(20, 3), 17)
	assert.equal(nextOffsetAfterRemoval(2, 5), 0)
	assert.equal(nextOffsetAfterRemoval(20, -2), 20)
})

test("CE-4 bulk-insert regression: duplicate page does not stall nextOffset", () => {
	const page1 = Array.from({ length: 20 }, (_, i) => ({ name: `row-${i + 1}` }))
	let items = mergePageRows([], page1, 0)
	let nextOffset = nextOffsetAfterPage(0, page1.length, 20)
	assert.equal(items.length, 20)
	assert.equal(nextOffset, 20)

	// 20 new rows inserted at the top shift existing rows down, so start=20 returns the same 20 rows.
	items = mergePageRows(items, page1, nextOffset)
	nextOffset = nextOffsetAfterPage(nextOffset, page1.length, 20)
	assert.equal(items.length, 20)
	assert.equal(nextOffset, 40)
	assert.ok(nextOffset > 20)
})

test("filtered applyStatusFilter removal decrements nextOffset so no rows are skipped", () => {
	const rows = Array.from({ length: 20 }, (_, i) => ({
		name: `row-${i + 1}`,
		status: "Pending",
	}))
	let nextOffset = nextOffsetAfterPage(0, rows.length, 20)
	assert.equal(nextOffset, 20)

	let current = rows
	for (const name of ["row-1", "row-2", "row-3"]) {
		const before = current.length
		current = applyStatusFilter(current, name, "Rejected", false)
		const removed = Math.max(0, before - current.length)
		nextOffset = nextOffsetAfterRemoval(nextOffset, removed)
	}

	assert.equal(current.length, 17)
	assert.equal(nextOffset, 17)
})

test("full-page removal resets nextOffset back to start so reloading avoids skipping rows", () => {
	const start = 20
	const page2 = Array.from({ length: 20 }, (_, i) => ({
		name: `row-${i + 21}`,
		status: "Pending",
	}))
	let nextOffset = nextOffsetAfterPage(start, page2.length, 20)
	assert.equal(nextOffset, 40)

	let current = page2
	for (const row of page2) {
		const before = current.length
		current = applyStatusFilter(current, row.name, "Rejected", false)
		const removed = Math.max(0, before - current.length)
		nextOffset = nextOffsetAfterRemoval(nextOffset, removed)
	}

	assert.equal(current.length, 0)
	assert.equal(nextOffset, start)
})
