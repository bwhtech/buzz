<script setup lang="ts">
import { renderStyleThumb } from "@public/js/backgrounds/catalog"
import type { Colours, Mode } from "@public/js/backgrounds/runtime"
import { useThrottleFn } from "@vueuse/core"
import { onMounted, useTemplateRef, watch } from "vue"

const props = withDefaults(
	defineProps<{
		family: string
		backgroundStyle: string
		colors: Colours
		mode: Mode
		width: number
		height: number
		/** CSS pixels of page the thumbnail shows. */
		span: number
		silhouette?: boolean
	}>(),
	{ silhouette: false },
)

const canvas = useTemplateRef<HTMLCanvasElement>("canvas")

function paint() {
	if (!canvas.value) return
	const scale = Math.max(devicePixelRatio || 1, 2)
	canvas.value.width = Math.round(props.width * scale)
	canvas.value.height = Math.round(props.height * scale)
	const { colors, mode, span, silhouette } = props
	renderStyleThumb(canvas.value, props.family, props.backgroundStyle, {
		colors,
		mode,
		span,
		silhouette,
	})
}

watch(() => [props.family, props.backgroundStyle, props.mode], paint)
// A colour picker drag sends many colours a second; one repaint per 100ms keeps up.
watch(() => props.colors, useThrottleFn(paint, 100, true))
// Thumbnails that draw text need the fonts first.
onMounted(() => {
	paint()
	document.fonts.ready.then(paint)
})
</script>

<template>
	<!-- The parent sizes it in CSS; width and height are that box, for the backing store. -->
	<canvas ref="canvas" aria-hidden="true" />
</template>
