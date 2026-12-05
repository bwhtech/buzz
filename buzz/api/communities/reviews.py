import frappe

from buzz.api.communities.exceptions import CannotReviewRequests, RequestNotApproved, RequestNotPending
from buzz.api.communities.notifications import notify_reviewed
from buzz.api.communities.queries import request_rows
from buzz.api.communities.schemas import CommunityQueue, ExternalEvent
from buzz.api.communities.submissions import external_request
from buzz.permissions import has_team_access

REQUEST = "Community Event Request"


class CommunityReview:
	"""A community's queue: approve, reject or remove events from other teams, or add them."""

	def __init__(self, community: str):
		if not community or not has_team_access(community, "write", frappe.session.user):
			CannotReviewRequests.throw()
		self.community = community

	@classmethod
	def from_request(cls, request: str) -> tuple["CommunityReview", "frappe.model.document.Document"]:
		doc = frappe.get_doc(REQUEST, request)
		return cls(doc.community), doc

	def queue(self) -> CommunityQueue:
		rows = request_rows(community=self.community, status=("Pending", "Approved"))
		pending = sorted(
			(row for row in rows if row.status == "Pending"), key=lambda row: row.creation, reverse=True
		)
		approved = [row for row in rows if row.status == "Approved"]
		return CommunityQueue(pending=pending, approved=approved)

	def review(self, request, status: str, note: str | None = None) -> None:
		if request.status != "Pending":
			RequestNotPending.throw()
		self.set_status(request, status, note)
		notify_reviewed(request)

	def remove(self, request) -> None:
		if request.status != "Approved":
			RequestNotApproved.throw()
		self.set_status(request, "Rejected")

	def add(self, event: str) -> None:
		"""Lists an event straight away, reusing the event's earlier request if it has one."""
		name = frappe.db.get_value(REQUEST, {"event": event, "community": self.community})
		request = frappe.get_doc(REQUEST, name) if name else frappe.new_doc(REQUEST)
		request.update({"event": event, "community": self.community})
		request.submitted_by = request.submitted_by or frappe.session.user
		self.set_status(request, "Approved")

	def add_external_event(self, event: ExternalEvent) -> None:
		self.set_status(external_request(self.community, event), "Approved")

	def set_status(self, request, status: str, note: str | None = None) -> None:
		request.update({"status": status, "reviewed_by": frappe.session.user, "review_note": note})
		request.save(ignore_permissions=True)
		if status == "Approved":
			# Imported here: community_communications reaches back into this package.
			from buzz.api.community_communications.automations import on_community_event_approved

			on_community_event_approved(request)
