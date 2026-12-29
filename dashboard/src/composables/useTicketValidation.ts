import { toast, useCall } from "frappe-ui"
import { type Ref, ref } from "vue"

import beepFailSound from "@/assets/audio/beep-fail.wav"
import beepSound from "@/assets/audio/beep.wav"
import { findGuest, hasRoster, offline } from "@/composables/useOfflineCheckIn"
import type { ZoneStatus } from "@/types"
import type { TicketAddOnValue } from "@/types/Ticketing/TicketAddOnValue"
import { checkInError, isNetworkError } from "@/utils/offlineCheckIn"
import { serverErrorMessage } from "@/utils/serverError"

export interface ValidationTicket {
	id: string
	attendee_name: string
	attendee_email: string
	event_title: string
	ticket_type: string
	venue: string | null
	start_date: string | null
	start_time: string | null
	end_date: string | null
	end_time: string | null
	is_checked_in: boolean
	check_in_time: string | null
	check_in_date?: string | null
	booking_id: string
	add_ons: ValidationAddOn[]
}

// Check-in responses join the add-on title onto each stored add-on value.
interface ValidationAddOn extends TicketAddOnValue {
	add_on_title?: string
}

interface PaymentDetails {
	name?: string
	amount?: number
	currency?: string
}

export interface ValidationResult {
	message?: string
	error?: string
	ticket?: ValidationTicket
	payment_details?: PaymentDetails
	zones?: ZoneStatus[]
}

const isProcessingTicket = ref(false)
const validationResult = ref<ValidationResult | null>(null)
// The zone scans are checked against; empty checks the ticket alone.
const scanZone = ref("")

let lastToastMessage: string | null = null
let lastToastTime = 0
let pendingTicketId: string | null = null
const TOAST_DEBOUNCE_MS = 500

// The beep is a nicety: offline before it was ever played, its file may not be at hand.
const playSound = (sound: string): void => {
	new Audio(sound).play().catch(() => {})
}

// A buzz as well, for a desk too loud to hear the beep.
export const playSuccessBeep = (): void => {
	playSound(beepSound)
	navigator.vibrate?.(40)
}

const showDebouncedToast = (message: string): void => {
	const now = Date.now()
	if (lastToastMessage === message && now - lastToastTime < TOAST_DEBOUNCE_MS) return
	lastToastMessage = message
	lastToastTime = now
	toast.error(message)
}

const accept = (data: ValidationResult) => {
	validationResult.value = data
	isProcessingTicket.value = false
	playSuccessBeep()
}

const refuse = (message: string) => {
	validationResult.value = null
	isProcessingTicket.value = false
	showDebouncedToast(message)
	playSound(beepFailSound)
	navigator.vibrate?.([80, 60, 80])
}

// Offline, the same checks as the server's, against the guest list saved on the device.
// With no zone the server checks only the ticket, so here that is whether it is listed.
const validateOffline = (ticketId: string) => {
	const guest = findGuest(ticketId)
	if (!guest) return refuse(__("This ticket is not in the guest list saved on this device"))
	const error = scanZone.value && checkInError(guest, scanZone.value)
	if (error) return refuse(error)
	// The page reads the guest from its own list, so the ticket needs only its ID.
	accept({ ticket: { id: guest.name } as ValidationTicket, zones: guest.zones })
}

const validateTicketResource = useCall<ValidationResult, { ticket_id: string; zone?: string }>({
	url: "/api/v2/method/buzz.api.checkin.validate_ticket_for_checkin",
	method: "POST",
	immediate: false,
	onSuccess: (data) => {
		pendingTicketId = null
		accept(data)
	},
	onError: (error) => {
		const ticket = pendingTicketId
		pendingTicketId = null
		if (ticket && isNetworkError(error) && hasRoster()) return validateOffline(ticket)
		refuse(serverErrorMessage(error) || __("Could not check this ticket. Try again."))
	},
})

const validateTicket = (ticketId: string): void => {
	if (offline.value) return validateOffline(ticketId)
	pendingTicketId = ticketId
	isProcessingTicket.value = true
	validateTicketResource
		.submit({
			ticket_id: ticketId,
			...(scanZone.value && { zone: scanZone.value }),
		})
		.catch(() => {})
}

/** Scan state shared by the scanner and the page that opens the scanned guest. */
export function useTicketValidation(): {
	isProcessingTicket: Ref<boolean>
	validationResult: Ref<ValidationResult | null>
	validateTicket: (ticketId: string) => void
	scanZone: Ref<string>
} {
	return { isProcessingTicket, validationResult, validateTicket, scanZone }
}
