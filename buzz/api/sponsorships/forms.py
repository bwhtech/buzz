import frappe
from frappe import _

from buzz.api.forms.services import CustomFormService
from buzz.users import email_of

ENQUIRY_DOCTYPE = "Sponsorship Enquiry"
SUBMISSION_METHOD = "buzz.api.sponsorships.submit_enquiry_form"


class SponsorFormService(CustomFormService):
	"""Serve the event's sponsorship Buzz Form through the shared custom form machinery."""

	def form_data(self):
		response = super().form_data()
		response.submission_method = SUBMISSION_METHOD
		return response

	@property
	def form_doctype(self):
		return ENQUIRY_DOCTYPE

	def check_login(self):
		"""Sponsor enquiry forms are always public."""

	def renderable_fields(self):
		fields = super().renderable_fields()
		for field in fields:
			if field["fieldname"] == "contact_email":
				field["reqd"] = 1
				field["default"] = email_of(frappe.session.user)
		return fields

	def prepare_submission(self, enquiry):
		enquiry.enquiry_form = self.form.name
		enquiry.contact_email = enquiry.contact_email or email_of(frappe.session.user)
		self.validate_tier_belongs_to_event(enquiry.tier)

	def validate_tier_belongs_to_event(self, tier):
		if not tier:
			return
		event, enabled = frappe.db.get_value("Sponsorship Tier", tier, ["event", "enabled"]) or (None, 0)
		if str(event) != str(self.event.name):
			frappe.throw(_("Select a sponsorship tier from this event."))
		if not enabled:
			frappe.throw(_("Select an available sponsorship tier from this event."))
