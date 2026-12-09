from urllib.parse import urlencode

from frappe.utils import cint, get_url


class Paging:
	"""A searchable public listing shown a page at a time, at <path>?q=<query>&page=<number>."""

	def __init__(self, path: str, query: str | None, page: int | str | None, length: int):
		self.path = path
		self.query = (query or "").strip()
		self.page = max(cint(page), 1)
		self.length = length

	@property
	def offset(self) -> int:
		return (self.page - 1) * self.length

	def url(self, page: int) -> str:
		params = {key: value for key, value in (("q", self.query), ("page", page)) if value and value != 1}
		return f"{self.path}?{urlencode(params)}" if params else self.path

	def meta(self) -> dict:
		"""A search result is not its own page: canonical to the listing, kept out of the index."""
		if self.query:
			return {"url": get_url(self.path), "robots": "noindex, follow"}
		return {"url": get_url(self.url(self.page))}

	def links(self, has_next: bool) -> dict:
		return {
			"previous_url": self.url(self.page - 1) if self.page > 1 else None,
			"next_url": self.url(self.page + 1) if has_next else None,
		}
