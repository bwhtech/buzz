<!-- Holds the checkout header and first step's shape while the booking data loads. -->
<template>
	<div class="motion-safe:animate-pulse" role="status" :aria-label="__('Loading')">
		<div
			class="flex h-[68px] items-center justify-center border-b border-outline-gray-1 lg:h-[57px]"
		>
			<div class="h-4 w-40 rounded bg-surface-gray-2" />
		</div>
		<div
			class="mx-auto grid max-w-xl items-start gap-10 px-4 pt-5 md:px-6 lg:max-w-6xl lg:grid-cols-[190px_minmax(0,1fr)_320px] lg:pt-7"
		>
			<div class="hidden flex-col gap-6 lg:flex">
				<div v-for="index in 4" :key="index" class="h-9 rounded bg-surface-gray-2" />
			</div>
			<div class="flex flex-col gap-6">
				<div class="flex flex-col gap-2">
					<div class="h-7 w-56 rounded bg-surface-gray-2" />
					<div class="h-5 w-72 max-w-full rounded bg-surface-gray-2" />
				</div>
				<div class="h-40 rounded-5 bg-surface-gray-2" />
			</div>
			<div class="hidden flex-col gap-3 lg:flex">
				<div class="h-48 rounded-5 bg-surface-gray-2" />
				<div class="h-10 rounded bg-surface-gray-2" />
			</div>
		</div>
	</div>
</template>
