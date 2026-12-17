from collections.abc import Callable
from typing import Any, Literal

from frappe.mcp.tools import Tool, ToolArguments
from pydantic import Field

FormType = Literal["registration", "attendee", "talk_proposal", "sponsorship", "feedback"]
Audience = Literal["Guests", "Speakers", "Sponsors"]


class PageArguments(ToolArguments):
	start: int = Field(default=0, ge=0)
	limit: int = Field(default=20, ge=1, le=50)


def require(condition: bool, message: str) -> None:
	if not condition:
		raise ValueError(message)


def only(args: ToolArguments, allowed: set[str] | frozenset[str], label: str) -> None:
	# Some clients send every schema key, with null for the ones an action does not use.
	extra = {name for name in args.model_fields_set - allowed if getattr(args, name) is not None}
	require(
		not extra,
		f"{', '.join(sorted(extra))} not valid for {label}; it takes {', '.join(sorted(allowed))}",
	)


def read_only_tool(
	name: str,
	description: str,
	arguments: type[ToolArguments],
	handler: Callable[..., Any],
	*,
	open_world: bool = False,
) -> Tool:
	return Tool(
		name=name,
		description=description,
		arguments=arguments,
		handler=handler,
		annotations=annotations(name, readOnlyHint=True, openWorldHint=open_world),
	)


def write_tool(
	name: str,
	description: str,
	arguments: type[ToolArguments],
	handler: Callable[..., Any],
	*,
	destructive: bool = True,
	idempotent: bool = False,
	open_world: bool = False,
) -> Tool:
	return Tool(
		name=name,
		description=description,
		arguments=arguments,
		handler=handler,
		annotations=annotations(
			name,
			readOnlyHint=False,
			destructiveHint=destructive,
			idempotentHint=idempotent,
			openWorldHint=open_world,
		),
	)


def annotations(name: str, **hints: bool) -> dict[str, Any]:
	return {"title": name.replace("_", " ").capitalize(), **hints}
