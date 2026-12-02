<script setup lang="ts" generic="Row">
import { useResizeObserver } from "@vueuse/core"
import { computed, ref } from "vue"

import type { TableColumn } from "./dataTable"

// Columns can pin to the left or right edge and stay put while the columns between them
// scroll sideways. A pinned column needs a fixed width, since its offset is the sum of
// the pinned widths before it. When the table is too narrow, pins drop until the middle
// has room to scroll.
const props = defineProps<{
	columns: TableColumn[]
	rows: Row[]
	rowKey: (row: Row) => string
	// Rows open on click; off for a reader who cannot act on them.
	clickable?: boolean
}>()
const emit = defineEmits<{ open: [row: Row] }>()
defineSlots<{ cell(props: { row: Row; column: TableColumn }): unknown }>()

const MIN_SCROLL_ROOM = 140

const scroller = ref<HTMLElement | null>(null)
const table = ref<HTMLElement | null>(null)
const scrollLeft = ref(0)
const maxScroll = ref(0)
const containerWidth = ref(Infinity)

function measure() {
	const element = scroller.value
	if (!element) return
	scrollLeft.value = element.scrollLeft
	maxScroll.value = element.scrollWidth - element.clientWidth
	containerWidth.value = element.clientWidth
}
// The table grows with its rows and columns while the box around it stays the same size.
useResizeObserver([scroller, table], measure)

// Columns keep the order given: a pinned one between others sits in place and sticks
// only once scrolling would carry it past its edge.
const ordered = computed(() => props.columns)

// Drop order: extra left pins first, then the right pins, then the first left pin.
const kept = computed(() => {
	const left = props.columns.filter((column) => column.pin === "left")
	const right = props.columns.filter((column) => column.pin === "right")
	const byPriority = [...left.slice(0, 1), ...right, ...left.slice(1)]
	const room = containerWidth.value - MIN_SCROLL_ROOM
	while (byPriority.length && totalWidth(byPriority) > room) byPriority.pop()
	return new Set(byPriority.map((column) => column.key))
})

const totalWidth = (columns: TableColumn[]) =>
	columns.reduce((sum, column) => sum + column.width, 0)
const pinOf = (column: TableColumn) => (kept.value.has(column.key) ? column.pin : undefined)
const leftPinned = computed(() => ordered.value.filter((column) => pinOf(column) === "left"))
const rightPinned = computed(() => ordered.value.filter((column) => pinOf(column) === "right"))

const offset = (pinned: TableColumn[], column: TableColumn) =>
	totalWidth(pinned.slice(0, pinned.indexOf(column)))

// Offsets add up the pinned widths nearer the edge, so the innermost pin on each side
// can stretch like the scrolling columns.
const isInnermostPin = (column: TableColumn) =>
	column === leftPinned.value.at(-1) || column === rightPinned.value[0]

function columnStyle(column: TableColumn) {
	const width = `${column.width}px`
	if (!pinOf(column)) return { minWidth: width }
	if (isInnermostPin(column)) return pinOffset(column, { minWidth: width })
	return pinOffset(column, { width, minWidth: width, maxWidth: width })
}

function pinOffset(column: TableColumn, style: Record<string, string>) {
	if (pinOf(column) === "left") style.left = `${offset(leftPinned.value, column)}px`
	if (pinOf(column) === "right") style.right = `${offset(rightPinned.value.toReversed(), column)}px`
	return style
}

// A pinned column casts a shadow over the scrolling ones only while some are under it.
function shadowClass(column: TableColumn) {
	if (column === leftPinned.value.at(-1) && scrollLeft.value > 1)
		return "shadow-[6px_0_8px_-6px_rgba(0,0,0,0.18)]"
	if (column === rightPinned.value[0] && scrollLeft.value < maxScroll.value - 1)
		return "shadow-[-6px_0_8px_-6px_rgba(0,0,0,0.18)]"
	return ""
}

function cellClass(column: TableColumn) {
	return [
		"border-b border-outline-gray-1 px-3 transition-shadow duration-150 ease-out",
		column.align === "right" && "text-right",
		pinOf(column) && "sticky z-[1] bg-surface-elevation-1",
		pinOf(column) && props.clickable && "[@media(hover:hover)]:group-hover:bg-surface-gray-1",
		shadowClass(column),
		column.class,
	]
}
</script>

<template>
	<div ref="scroller" class="overflow-x-auto overscroll-x-contain" @scroll.passive="measure">
		<table ref="table" class="w-full border-separate border-spacing-0">
			<thead class="text-left text-sm text-ink-gray-5">
				<tr>
					<th
						v-for="column in ordered"
						:key="column.key"
						scope="col"
						class="h-8 whitespace-nowrap font-normal"
						:class="cellClass(column)"
						:style="columnStyle(column)"
					>
						{{ column.label }}
					</th>
				</tr>
			</thead>
			<tbody class="text-base">
				<tr
					v-for="row in rows"
					:key="rowKey(row)"
					class="group h-10 transition-colors duration-150 ease-out motion-reduce:transition-none"
					:class="clickable && 'cursor-pointer [@media(hover:hover)]:hover:bg-surface-gray-1'"
					@click="clickable && emit('open', row)"
				>
					<td
						v-for="column in ordered"
						:key="column.key"
						:class="cellClass(column)"
						:style="columnStyle(column)"
					>
						<slot name="cell" :row="row" :column="column" />
					</td>
				</tr>
			</tbody>
		</table>
	</div>
</template>
