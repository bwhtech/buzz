# Copyright (c) 2025, BWH Studios and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.model.mapper import get_mapped_doc
from frappe.query_builder import Criterion
from frappe.utils import cstr, escape_html, getdate

from buzz import telemetry
from buzz.comments import dashboard_url
from buzz.emails import notify_by_email
from buzz.permissions import as_sql, derived_criterion, derived_has_permission
from buzz.proposals.description import DescriptionFormatter
from buzz.subscriptions import notify_event_team
from buzz.users import email_of


def get_speaker_query_conditions(user: str) -> Criterion:
	proposal = frappe.qb.DocType("Talk Proposal")
	speaker = frappe.qb.DocType("Proposal Speaker")
	# Guest form submissions leave owner/submitted_by as "Guest", so speakers
	# are matched by their email in the speakers child table.
	speaker_rows = (
		frappe.qb.from_(speaker)
		.select(speaker.parent)
		.where((speaker.parenttype == "Talk Proposal") & (speaker.email == (email_of(user) or "")))
	)
	return (proposal.submitted_by == user) | (proposal.owner == user) | proposal.name.isin(speaker_rows)


def get_permission_query_conditions(user: str | None = None, doctype: str | None = None) -> str | None:
	user = user or frappe.session.user
	team_conditions = derived_criterion(user, "Talk Proposal")
	if team_conditions is None:
		return None

	return as_sql(get_speaker_query_conditions(user) | team_conditions)


def is_speaker_on(doc, user: str) -> bool:
	if user in (doc.submitted_by, doc.owner):
		return True
	# User emails are stored lowercase, but guest-entered speaker emails keep
	# their original casing.
	email = (email_of(user) or "").lower()
	return bool(email) and any((speaker.email or "").lower() == email for speaker in doc.speakers)


def has_talk_proposal_permission(doc, ptype: str | None = None, user: str | None = None, **kwargs) -> bool:
	# Controller hooks can only deny access: True means "no objection" and
	# role permissions still apply, False blocks the document outright.
	user = user or frappe.session.user
	if ptype == "create" or doc.is_new():
		return True
	if is_speaker_on(doc, user):
		return True
	return derived_has_permission(doc, ptype=ptype, user=user)


PENDING = "Review Pending"
WITHDRAWN = "Withdrawn"


class TalkProposal(Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		from buzz.proposals.doctype.proposal_speaker.proposal_speaker import ProposalSpeaker
		from buzz.ticketing.doctype.additional_field.additional_field import AdditionalField

		additional_fields: DF.Table[AdditionalField]
		description: DF.TextEditor | None
		formatted_description: DF.TextEditor | None
		event: DF.Link
		phone: DF.Phone | None
		speakers: DF.Table[ProposalSpeaker]
		status: DF.Link
		submitted_by: DF.Link | None
		title: DF.Data
	# end: auto-generated types

	@property
	def formatted_description(self) -> str:
		return DescriptionFormatter(self.description).html()

	@property
	def speaker_emails(self) -> set[str]:
		return {speaker.email.lower() for speaker in self.speakers if speaker.email}

	@property
	def is_closed(self) -> bool:
		if self.status != PENDING:
			return True

		dates = frappe.db.get_value("Buzz Event", self.event, ["start_date", "end_date"], as_dict=True)
		if not dates:
			return True

		# A run that ends today is not over yet, so end_date decides.
		last = dates.end_date or dates.start_date
		return bool(last) and last < getdate()

	def validate(self):
		self.validate_event_is_unchanged()

		if not self.submitted_by:
			self.submitted_by = frappe.session.user

		self.restrict_speaker_changes()

	def validate_event_is_unchanged(self):
		"""A proposal stays with the event it was submitted to, whoever is saving it."""
		before = self.get_doc_before_save()
		if not before or not before.event:
			return

		# cstr: an autoincrement name is an int in memory and a string out of the database.
		if cstr(self.event) != cstr(before.event):
			frappe.throw(
				_("A proposal cannot be moved to another event. Submit a new one there instead."),
				frappe.CannotChangeConstantError,
			)

	def restrict_speaker_changes(self):
		"""The drawer's rules, on the server: a speaker holds plain write on the document."""
		before = self.get_doc_before_save()
		user = frappe.session.user
		if not before or not is_speaker_on(before, user):
			return
		# Safe on the incoming document only because validate_event_is_unchanged has already
		# refused any change to `event`, which is what decides the team here.
		if derived_has_permission(self, ptype="write", user=user):
			return

		if before.is_closed:
			frappe.throw(_("This proposal can no longer be changed."), frappe.PermissionError)

		if self.status not in (before.status, WITHDRAWN):
			frappe.throw(_("A proposal can only be withdrawn."), frappe.PermissionError)

		if self.submitted_by != before.submitted_by:
			frappe.throw(_("A proposal stays with its submitter."), frappe.PermissionError)

		# Dropping your own row would take away your access to the proposal.
		email = (email_of(user) or "").lower()
		if email in before.speaker_emails and email not in self.speaker_emails:
			frappe.throw(_("You cannot remove yourself from a proposal."), frappe.PermissionError)

	def on_update(self):
		# Not on insert: a proposal imported as decided was never waiting on an answer.
		if (
			not self.flags.in_insert
			and self.has_value_changed("status")
			and self.status in ("Accepted", "Rejected")
		):
			self.email_decision()

	def email_decision(self) -> None:
		if not self.speaker_emails:
			return
		event = frappe.get_cached_doc("Buzz Event", self.event)
		accepted = self.status == "Accepted"
		subject = (
			_("Your talk {0} was accepted for {1}") if accepted else _("Update on your talk {0} for {1}")
		).format(self.title, event.title)
		message = (
			_("Good news: {0} is on the programme for {1}. The organizers will be in touch with the details.")
			if accepted
			else _(
				"Thank you for proposing {0} for {1}. The organizers could not fit it into the programme this time."
			)
		).format(frappe.bold(escape_html(self.title)), frappe.bold(escape_html(event.title)))
		notify_by_email(
			title=subject,
			message=message,
			event=event,
			recipients=sorted(self.speaker_emails),
			reference_doctype=self.doctype,
			reference_name=self.name,
		)

	def after_insert(self):
		telemetry.capture("talk_proposal_submitted", {"speakers": telemetry.count_bucket(len(self.speakers))})
		event_title = frappe.get_cached_value("Buzz Event", self.event, "title")
		notify_event_team(
			self.event,
			_("New talk proposal for {0}: {1}").format(event_title, self.title),
			self.doctype,
			self.name,
			dashboard_url(self.doctype, self.name),
		)

	@frappe.whitelist(methods=["POST"])
	def create_talk(self):
		# A listed speaker holds write on their own proposal, so has_permission("write")
		# would wave them through their own acceptance. Accepting belongs to the event's
		# team, which is what the derived rule asks on its own. That rule waves through a
		# team-less document, which cannot happen here: Buzz Event.team is mandatory.
		if not derived_has_permission(self, ptype="write"):
			frappe.throw(_("Only the event's team can accept a proposal."), frappe.PermissionError)

		talk = get_mapped_doc("Talk Proposal", self.name, {"Talk Proposal": {"doctype": "Event Talk"}})
		# Event Talk.validate refuses a second talk for the same proposal, and the mapper
		# cannot fill a field the source doctype does not have.
		talk.proposal = self.name

		emails = list({speaker.email.lower() for speaker in self.speakers if speaker.email})
		existing_users = (
			{
				row.email.lower(): row.name
				for row in frappe.get_all("User", filters={"email": ["in", emails]}, fields=["name", "email"])
			}
			if emails
			else {}
		)
		profiles_by_user = (
			{
				row.user.lower(): row.name
				for row in frappe.get_all(
					"Speaker Profile",
					filters={"user": ["in", list(existing_users.values())]},
					fields=["name", "user"],
				)
			}
			if existing_users
			else {}
		)

		for speaker in self.speakers:
			email_key = (speaker.email or "").lower()
			user = existing_users.get(email_key)
			if not user:
				user = (
					frappe.get_doc(
						{
							"doctype": "User",
							"first_name": speaker.first_name,
							"last_name": speaker.last_name,
							"email": speaker.email,
							"user_type": "Website User",
						}
					)
					# Checked above: only System Manager may create a User, not the event's team.
					.insert(ignore_permissions=True)
					.name
				)
				existing_users[email_key] = user

			speaker_profile = profiles_by_user.get(user.lower())
			if not speaker_profile:
				speaker_profile = (
					frappe.get_doc({"doctype": "Speaker Profile", "user": user})
					.insert(ignore_permissions=True)
					.name
				)
				profiles_by_user[user.lower()] = speaker_profile

			talk.append("speakers", {"speaker": speaker_profile})

		talk.save()
		self.status = "Accepted"
		self.save()
		return talk
