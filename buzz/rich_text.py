NON_BREAKING_SPACES = ("&nbsp;", "&#160;", "&#xa0;", "\u00a0")


def breakable_spaces(html: str | None) -> str:
	"""Turns non-breaking spaces into plain ones. Text pasted from Google Docs or Word joins
	every word with them, so a paragraph reads as one long word and runs off the page."""
	html = html or ""
	for space in NON_BREAKING_SPACES:
		html = html.replace(space, " ")
	return html
