<template>
	<div v-if="cancellationRequest" class="mb-6">
		<div class="bg-surface-blue-1 border border-outline-blue-1 rounded-6 p-4">
			<div class="flex items-center">
				<LucideInfo class="w-5 h-5 text-ink-blue-5 mr-3" />
				<div>
					<h3 class="text-ink-blue-6 font-semibold">
						{{ __("Cancellation Requested") }}
					</h3>
					<p class="text-ink-blue-5">
						{{
							cancellationRequest.cancel_full_booking
								? __("You asked to cancel the whole booking on {0}.", [
										formatDate(cancellationRequest.creation),
									])
								: __("You asked to cancel some of your tickets on {0}.", [
										formatDate(cancellationRequest.creation),
									])
						}}
						<template v-if="cancellationRequest.status === 'In Review'">
							{{ __("Your tickets stay valid until the organizer accepts.") }}
						</template>
					</p>
				</div>
			</div>
		</div>
	</div>
</template>

<script setup lang="ts">
import LucideInfo from "~icons/lucide/info"

defineProps<{
	cancellationRequest?: Record<string, any> | null
}>()

const formatDate = (dateString: string) => {
	return new Date(dateString).toLocaleDateString()
}
</script>
