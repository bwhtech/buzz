export interface TableColumn {
	key: string
	label: string
	// Pixels. Fixed for pinned columns, the least a scrolling column shrinks to otherwise.
	width: number
	pin?: "left" | "right"
	align?: "left" | "right"
	// Extra classes on the column's header and cells, e.g. to highlight it.
	class?: string
}
