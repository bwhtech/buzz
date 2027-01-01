import frappe
from frappe.rate_limiter import rate_limit

from buzz.api.communities import creation
from buzz.api.communities.queries import find_upcoming_event
from buzz.api.communities.reviews import CommunityReview
from buzz.api.communities.schemas import (
	CommunityQueue,
	CreatedCommunity,
	EventOption,
	EventRequests,
	ExternalEvent,
)
from buzz.api.communities.submissions import EventSubmissions, submit_external_request, submittable_events
from buzz.api.events.schemas import RouteAvailability


@frappe.whitelist()
def get_event_requests(event: str) -> EventRequests:
	return EventSubmissions(event).overview()


@frappe.whitelist()
def get_submittable_events(community: str) -> list[EventOption]:
	return submittable_events(community)


@frappe.whitelist(methods=["POST"])
def submit_event(event: str, community: str) -> None:
	EventSubmissions(event).submit(community)


@frappe.whitelist(methods=["POST"])
def resubmit_request(request: str) -> None:
	submissions, doc = EventSubmissions.from_request(request)
	submissions.resubmit(doc)


@frappe.whitelist(methods=["POST"])
def withdraw_request(request: str) -> None:
	submissions, doc = EventSubmissions.from_request(request)
	submissions.withdraw(doc)


@frappe.whitelist()
def get_requests(community: str) -> CommunityQueue:
	return CommunityReview(community).queue()


@frappe.whitelist(methods=["POST"])
def approve_request(request: str) -> None:
	community_review, doc = CommunityReview.from_request(request)
	community_review.review(doc, "Approved")


@frappe.whitelist(methods=["POST"])
def reject_request(request: str, note: str | None = None) -> None:
	community_review, doc = CommunityReview.from_request(request)
	community_review.review(doc, "Rejected", note)


@frappe.whitelist(methods=["POST"])
def remove_event(request: str) -> None:
	community_review, doc = CommunityReview.from_request(request)
	community_review.remove(doc)


@frappe.whitelist(methods=["POST"])
def add_event(community: str, event: str) -> None:
	CommunityReview(community).add(event)


@frappe.whitelist()
def find_event(url: str) -> EventOption:
	return find_upcoming_event(url)


@frappe.whitelist(methods=["POST"])
def add_external_event(community: str, event: ExternalEvent) -> None:
	CommunityReview(community).add_external_event(event)


@frappe.whitelist(methods=["POST"])
def submit_external_event(community: str, event: ExternalEvent) -> None:
	submit_external_request(community, event)


# nosemgrep: guest-whitelisted-method
@frappe.whitelist(allow_guest=True, methods=["GET"])
@rate_limit(limit=60, seconds=60)
def check_community_slug(slug: str) -> RouteAvailability:
	return creation.slug_availability(slug)


def creation_limit() -> int:
	# Unlimited in developer mode, so the flow can be tried over and over.
	return 10**6 if frappe.conf.developer_mode else 5


@frappe.whitelist(methods=["POST"])
@rate_limit(limit=creation_limit, seconds=60 * 60)
def create_community(
	team_name: str, slug: str, logo: str | None = None, short_description: str | None = None
) -> CreatedCommunity:
	return creation.create_community(team_name, slug, logo, short_description)
