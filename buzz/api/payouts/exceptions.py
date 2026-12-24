from frappe import _lt

from buzz.api.exceptions import BuzzAPIError, NotPermitted


class SplitPaymentsDisabled(NotPermitted):
	message = _lt("Split payments are not turned on.")


class NotTeamOwner(NotPermitted):
	message = _lt("Only a team Owner can manage the team's payout account.")


class ConsentMissing(BuzzAPIError):
	title = _lt("Consent Needed")
	message = _lt("Agree to share your details with the payment gateway first.")


class GatewayNotSplitCapable(BuzzAPIError):
	title = _lt("Gateway Not Supported")
	message = _lt("This payment gateway cannot split payments.")
