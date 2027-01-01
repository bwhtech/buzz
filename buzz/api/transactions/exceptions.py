from frappe import _lt

from buzz.api.exceptions import Conflict, ResourceNotFound


class TransactionNotFound(ResourceNotFound):
	title = _lt("Transaction Not Found")
	message = _lt("This transaction does not exist.")


class CancellationRequestNotFound(ResourceNotFound):
	title = _lt("Request Not Found")
	message = _lt("This cancellation request does not exist.")


class CannotRefund(Conflict):
	title = _lt("Cannot Refund")
	message = "{reason}"


class RefundsNotOffered(Conflict):
	title = _lt("Cannot Refund")
	message = _lt("Refunds are not available for this booking.")


class RequestAwaitingAnswer(Conflict):
	title = _lt("Answer The Request")
	message = _lt("This buyer asked to cancel. Answer the request first.")


class CancellationAlreadyAnswered(Conflict):
	title = _lt("Already Answered")
	message = _lt("This cancellation request has already been answered.")


class RefundOnItsWay(Conflict):
	title = _lt("Refund On Its Way")
	message = _lt("A refund for this request is already on its way.")


class NothingRefundable(Conflict):
	title = _lt("Nothing To Refund")
	message = _lt("These tickets are checked in or already being refunded. Decline the request instead.")


class RefundUnavailable(Conflict):
	title = _lt("Nothing Would Be Refunded")
	message = _lt("{reason} No tickets were cancelled.")
