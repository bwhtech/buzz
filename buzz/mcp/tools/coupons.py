from typing import Literal

from frappe.mcp.tools import DocumentName, ToolArguments
from pydantic import Field

from buzz.api.events import get_event_coupons
from buzz.api.events.coupons import create_coupon, delete_coupon, update_coupon
from buzz.mcp.tools import read_only_tool, write_tool

DATE_OR_EMPTY = r"^(\d{4}-\d{2}-\d{2})?$"
CouponType = Literal["Promo Code", "Automatic", "Access Code"]
DiscountType = Literal["Percentage", "Flat Amount", "None"]
MinimumRequirement = Literal["None", "Minimum Order Amount", "Minimum Ticket Count"]


class CurrencyPrice(ToolArguments):
	currency: str = Field(min_length=3, max_length=3, description="ISO code, such as INR or USD")
	price: float = Field(gt=0)


class EventArguments(ToolArguments):
	event: DocumentName = Field(description="The event name from list_my_events")


class CouponFields(ToolArguments):
	coupon_type: CouponType | None = Field(
		default=None, description="Promo Code, Automatic, or Access Code (unlocks hidden ticket types)"
	)
	enabled: bool | None = None
	description: str | None = Field(default=None, description="Internal organizer note")
	discount_type: DiscountType | None = Field(
		default=None,
		description="Percentage, Flat Amount, or None (Access Code only; default for Access Code)",
	)
	discount_percentage: float | None = Field(default=None, gt=0, le=100)
	discount_amounts: list[CurrencyPrice] | None = Field(
		default=None, description="Per-currency amounts when discount_type is Flat Amount"
	)
	applies_to_all_ticket_types: bool | None = None
	ticket_types: list[DocumentName] | None = Field(
		default=None,
		description="Ticket type names from list_ticket_types (required and must be hidden for Access Code)",
	)
	minimum_requirement: MinimumRequirement | None = None
	minimum_order_amounts: list[CurrencyPrice] | None = Field(
		default=None, description="Per-currency minimums when minimum_requirement is Minimum Order Amount"
	)
	minimum_ticket_count: int | None = Field(default=None, ge=1)
	usage_limit: int | None = Field(default=None, ge=0, description="0 means unlimited")
	once_per_buyer: bool | None = None
	starts_on: str | None = Field(
		default=None, pattern=DATE_OR_EMPTY, description="YYYY-MM-DD; empty string clears"
	)
	expires_on: str | None = Field(
		default=None,
		pattern=DATE_OR_EMPTY,
		description="YYYY-MM-DD, not after event end; empty string clears",
	)


class CreateCouponArguments(CouponFields):
	event: DocumentName = Field(description="The event name from list_my_events")
	code: str = Field(
		min_length=1,
		description="Code typed at checkout for Promo/Access Code (A-Z, 0-9, -, _), or offer name for Automatic",
	)


class UpdateCouponArguments(CouponFields):
	coupon: str = Field(min_length=1, description="A coupon name from list_event_coupons")
	code: str | None = Field(default=None, min_length=1)


class CouponArguments(ToolArguments):
	coupon: str = Field(min_length=1, description="A coupon name from list_event_coupons")


LIST_EVENT_COUPONS = read_only_tool(
	name="list_event_coupons",
	description=(
		"List an event's promo codes, automatic discounts and access codes with usage counts, "
		"status and ticket types (including which tiers are hidden)."
	),
	arguments=EventArguments,
	handler=get_event_coupons,
)

CREATE_COUPON = write_tool(
	name="create_coupon",
	description=(
		"Create a promo code, automatic discount or access code for an event. For an Access Code, "
		"pass coupon_type='Access Code' and hidden ticket_types from list_ticket_types."
	),
	arguments=CreateCouponArguments,
	handler=create_coupon,
)

UPDATE_COUPON = write_tool(
	name="update_coupon",
	description=(
		"Change a coupon or access code (enable/disable, discount, limits, schedule or ticket types); "
		"fields left out keep their value. coupon: a name from list_event_coupons."
	),
	arguments=UpdateCouponArguments,
	handler=update_coupon,
	idempotent=True,
)

DELETE_COUPON = write_tool(
	name="delete_coupon",
	description=(
		"Delete an unused coupon or access code. Confirm with the user first; disable it with "
		"update_coupon(enabled=false) if it has already been used."
	),
	arguments=CouponArguments,
	handler=delete_coupon,
	destructive=True,
)

COUPON_READ_TOOLS = (LIST_EVENT_COUPONS,)
COUPON_WRITE_TOOLS = (CREATE_COUPON, UPDATE_COUPON, DELETE_COUPON)
