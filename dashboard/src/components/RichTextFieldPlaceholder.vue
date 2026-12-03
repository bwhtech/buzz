<!-- Holds the rich text editor's toolbar and empty box while its chunk loads. -->
<template>
	<div class="flex flex-col gap-1.5" role="status" :aria-label="__('Loading')">
		<div class="h-[33px] rounded-t-5 border border-b-0 border-outline-gray-2" />
		<div class="h-32 rounded-b-5 border border-outline-gray-2 bg-surface-gray-3" />
	</div>
</template>
