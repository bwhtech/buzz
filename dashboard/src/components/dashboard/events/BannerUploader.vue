<script setup lang="ts">
import ImageCropUploader from "@/components/common/ImageCropUploader.vue"

// Picks and crops an event's banner; the host draws the button through the slot.
defineEmits<{ uploaded: [url: string] }>()

// The picker is filtered to these, and the file that comes back is checked against the
// same list: `accept` is a hint the OS may ignore, and a drag-drop never consults it.
// Raster only — an SVG banner would be same-origin markup, which a banner has no need
// to be. Neither check is enforcement; the upload endpoint takes what it is given.
const IMAGE_TYPES = ["image/png", "image/jpeg", "image/webp", "image/gif"]

function validateImage(file: File): string | void {
	if (!IMAGE_TYPES.includes(file.type)) {
		return "Choose a PNG, JPEG, WebP or GIF image"
	}
}
</script>

<template>
	<!-- Always a JPEG: a banner needs no transparency, a 2400px PNG photo runs to megabytes,
		 and link previews read JPEG everywhere.
		 2:1 to match the event page's banner; the crop is baked into the uploaded file, so
		 every other place the banner appears keeps its own object-cover with no extra
		 field to carry a position. -->
	<ImageCropUploader
		:aspect-ratio="2"
		:output-width="2400"
		output-type="image/jpeg"
		:optimize="false"
		:file-types="IMAGE_TYPES"
		:validate-file="validateImage"
		@success="(file: { file_url: string }) => $emit('uploaded', file.file_url)"
	>
		<template #default="slotProps"><slot v-bind="slotProps" /></template>
	</ImageCropUploader>
</template>
