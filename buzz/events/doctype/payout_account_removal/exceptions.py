from frappe import _lt

from buzz.api.exceptions import BuzzAPIError


class NoPayoutAccountToRemove(BuzzAPIError):
	title = _lt("No Payout Account")
	message = _lt("There is no active payout account to remove.")


class RemovalAlreadyScheduled(BuzzAPIError):
	http_status_code = 409
	title = _lt("Not Allowed")
	message = _lt("This payout account is already scheduled for removal.")


class RemovalNotScheduled(BuzzAPIError):
	http_status_code = 409
	title = _lt("Not Allowed")
	message = _lt("No removal is scheduled for this payout account.")


class RemovalBlocked(BuzzAPIError):
	http_status_code = 409
	title = _lt("Not Yet")
	message = _lt("Money is still to be paid out, or a cancellation request is open.")
