<script setup lang="ts">
import { useResizeObserver } from "@vueuse/core"
import { ref, useTemplateRef, watch } from "vue"
import { useRoute } from "vue-router"

// The only part of the sidebar that scrolls. An edge fades only while rows sit past it, so
// a list that fits shows no fade.
const EDGE_ROOM = 40

const route = useRoute()
const scroller = useTemplateRef<HTMLElement>("scroller")
const content = useTemplateRef<HTMLElement>("content")
const hasAbove = ref(false)
const hasBelow = ref(false)
// Once someone scrolls the list, it stays where they left it until they open another page.
let scrolledByHand = false

function updateEdges() {
	const view = scroller.value
	if (!view || !content.value) return
	hasAbove.value = view.scrollTop > 1
	// Not scrollHeight: it still counts the old list while that slides out.
	hasBelow.value = content.value.offsetHeight - view.scrollTop - view.clientHeight > 1
}

// Not scrollIntoView: it would also scroll sideways while the list slides in.
function revealCurrentPage() {
	const view = scroller.value
	const row = view?.querySelector(`a[href$="${route.path}"]`)?.getBoundingClientRect()
	if (!view || !row) return
	const { top, bottom } = view.getBoundingClientRect()
	if (row.top < top) view.scrollTop -= top - row.top + EDGE_ROOM
	else if (row.bottom > bottom - EDGE_ROOM) view.scrollTop += row.bottom - bottom + EDGE_ROOM
}

function update() {
	if (!scrolledByHand) revealCurrentPage()
	updateEdges()
}
function onPageChange() {
	scrolledByHand = false
	update()
}
function onHandScroll() {
	scrolledByHand = true
}
// The rows and the footer's cards load late, and each changes the room the list has.
useResizeObserver([scroller, content], update)
watch(() => route.path, onPageChange, { flush: "post" })
</script>

<template>
	<!-- min-h-28: when even the footer barely fits, the whole sidebar scrolls instead. -->
	<div
		ref="scroller"
		class="sidebar-nav min-h-28 flex-1 overflow-y-auto overflow-x-hidden overscroll-contain [scrollbar-width:none] [&::-webkit-scrollbar]:hidden"
		:class="{ 'has-above': hasAbove, 'has-below': hasBelow }"
		data-testid="sidebar-nav"
		@scroll.passive="updateEdges"
		@wheel.passive="onHandScroll"
		@touchmove.passive="onHandScroll"
		@focusin="onHandScroll"
	>
		<div ref="content" class="p-2"><slot /></div>
	</div>
</template>

<style>
/* Registered so the fades can transition; they are global, not per component. */
@property --fade-above {
	syntax: "<length>";
	inherits: false;
	initial-value: 0px;
}
@property --fade-below {
	syntax: "<length>";
	inherits: false;
	initial-value: 0px;
}
</style>

<style scoped>
.sidebar-nav {
	/* Keyboard focus brings a row clear of the fade, not under it. */
	scroll-padding-block: 40px;
	mask-image: linear-gradient(
		to bottom,
		transparent,
		#000 var(--fade-above),
		#000 calc(100% - var(--fade-below)),
		transparent
	);
	transition:
		--fade-above 150ms ease-out,
		--fade-below 150ms ease-out;
}
.has-above {
	--fade-above: 24px;
}
.has-below {
	--fade-below: 40px;
}
@media (prefers-reduced-motion: reduce) {
	.sidebar-nav {
		transition: none;
	}
}
</style>
