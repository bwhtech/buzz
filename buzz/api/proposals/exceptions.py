from frappe import _lt

from buzz.api.exceptions import Conflict, ResourceNotFound


class ProposalFormMissing(ResourceNotFound):
	title = _lt("No Proposal Form")
	message = _lt("This event has no talk proposal form to open or close.")


class ProposalAlreadyAccepted(Conflict):
	title = _lt("Proposal Accepted")
	message = _lt("This proposal is already accepted and on the programme, so it cannot be rejected.")
