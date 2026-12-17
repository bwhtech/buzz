from frappe import _lt

from buzz.api.exceptions import BuzzAPIError, NotPermitted


class SplitPaymentsDisabled(NotPermitted):
	message = _lt("Split payments are not turned on.")


class NotTeamOwner(NotPermitted):
	message = _lt("Only a team Owner can manage the team's payout account.")


class GatewayNotSplitCapable(BuzzAPIError):
	title = _lt("Gateway Not Supported")
	message = _lt("This payment gateway cannot split payments.")


class GatewayRequired(BuzzAPIError):
	title = _lt("Choose a Gateway")
	message = _lt("Choose a payout gateway: {gateways}")
