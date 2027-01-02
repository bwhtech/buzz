<script setup lang="ts">
import { useResizeObserver } from "@vueuse/core"
import { ref, useTemplateRef, watch } from "vue"
import { useRoute } from "vue-router"

// The only part of the sidebar that scrolls. An edge fades only while rows sit past it, so
// a list that fits shows no fade.
const FADE = 40

const route = useRoute()
const scroller = useTemplateRef<HTMLElement>("scroller")
const content = useTemplateRef<HTMLElement>("content")
const fadeAbove = ref(0)
const fadeBelow = ref(0)
// Once someone scrolls the list, it stays where they left it until they open another page.
let scrolledByHand = false

function updateEdges() {
	const view = scroller.value
	if (!view || !content.value) return
	// Not scrollHeight: it still counts the old list while that slides out.
	const below = content.value.offsetHeight - view.scrollTop - view.clientHeight
	// Each fade grows with the distance scrolled, so it never pops in.
	fadeAbove.value = Math.min(Math.max(view.scrollTop, 0), FADE)
	fadeBelow.value = Math.min(Math.max(below, 0), FADE)
}

// Not scrollIntoView: it would also scroll sideways while the list slides in.
function revealCurrentPage() {
	const view = scroller.value
	const row = view?.querySelector(`a[href$="${route.path}"]`)?.getBoundingClientRect()
	if (!view || !row) return
	const { top, bottom } = view.getBoundingClientRect()
	if (row.top < top + FADE) view.scrollTop -= top + FADE - row.top
	else if (row.bottom > bottom - FADE) view.scrollTop += row.bottom - bottom + FADE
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
		class="sidebar-nav min-h-28 flex-1 overflow-y-auto overflow-x-hidden [scrollbar-width:none] [&::-webkit-scrollbar]:hidden"
		:style="{ '--fade-above': `${fadeAbove}px`, '--fade-below': `${fadeBelow}px` }"
		@scroll.passive="updateEdges"
		@wheel.passive="onHandScroll"
		@touchmove.passive="onHandScroll"
		@focusin="onHandScroll"
	>
		<div ref="content" class="p-2"><slot /></div>
	</div>
</template>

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
}
</style>
