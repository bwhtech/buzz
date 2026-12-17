"""Every kind of news Buzz sends its staff. Each notification names one, and a user's rules
choose how it reaches them. A new kind needs no schema change."""

from dataclasses import dataclass
from typing import Literal

Delivery = Literal["email", "inbox", "off"]
# Loudest first.
DELIVERIES: tuple[Delivery, ...] = ("email", "inbox", "off")


@dataclass(frozen=True)
class Kind:
	key: str
	label: str
	group: str
	default: Delivery = "email"


KINDS = {
	kind.key: kind
	for kind in (
		Kind("new_booking", "New bookings", "Guests", "inbox"),
		Kind("new_request", "Requests and waitlist entries", "Guests"),
		Kind("cancellation_request", "Cancellation requests", "Guests"),
		Kind("payment_window_lapsed", "Unpaid bookings that lapsed", "Guests"),
		Kind("payment_to_verify", "Payments to verify", "Payments"),
		Kind("refund_update", "Refunds processed or failed", "Payments"),
		Kind("talk_proposal", "Talk proposals", "Proposals"),
		Kind("sponsorship_enquiry", "Sponsorship enquiries", "Proposals"),
		Kind("co_host_update", "Co-host invites and replies", "Co-hosting"),
		Kind("community_submission", "Events submitted to your community", "Community"),
		Kind("mention", "Mentions in notes", "Activity"),
		Kind("record_activity", "Notes and replies on records you follow", "Activity"),
		Kind("event_proposal", "New event proposals", "Site"),
	)
}
