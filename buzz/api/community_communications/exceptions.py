from frappe import _lt

from buzz.api.exceptions import BuzzAPIError, NotPermitted


class CannotSendCommunityCommunication(NotPermitted):
	message = _lt("You cannot email this community's followers.")


class NotCancellable(BuzzAPIError):
	title = _lt("Cannot Cancel")
	message = _lt("Only a scheduled message that has not gone out yet can be cancelled.")


class DailyLimitReached(BuzzAPIError):
	title = _lt("Daily Limit Reached")
	message = _lt("A community can send {limit} messages a day. Try again tomorrow.")


class InvalidDigestFrequency(BuzzAPIError):
	title = _lt("Invalid Frequency")
	message = _lt("{value} is not a digest frequency. Choose Off, Weekly or Monthly.")
