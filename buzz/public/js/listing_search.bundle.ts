// Search on /events and /communities: results reload a short pause after the last key, without a
// full page load. It fetches the same server-rendered page, so the form is a plain GET without it.
const SEARCH_DELAY = 250

class ListingSearch {
	private timer = 0
	private request: AbortController | null = null

	constructor(
		private readonly form: HTMLFormElement,
		private readonly results: HTMLElement,
	) {
		const input = form.querySelector<HTMLInputElement>('input[name="q"]')!
		input.addEventListener("input", () => this.searchSoon(input.value))
		form.addEventListener("submit", (event) => {
			event.preventDefault()
			this.search(input.value)
		})
	}

	private searchSoon(query: string) {
		clearTimeout(this.timer)
		this.timer = window.setTimeout(() => this.search(query), SEARCH_DELAY)
	}

	// A newer search cancels the one still loading, so results never arrive out of order
	private search(query: string) {
		clearTimeout(this.timer)
		this.request?.abort()
		this.request = new AbortController()
		const target = new URL(this.form.action)
		const term = query.trim()
		if (term) target.searchParams.set("q", term)
		const url = target.pathname + target.search
		this.results.setAttribute("aria-busy", "true")
		fetch(url, { signal: this.request.signal })
			.then((response) => {
				if (!response.ok) throw new Error(`Search failed with ${response.status}`)
				return response.text()
			})
			.then((html) => this.show(url, html))
			.catch((error: Error) => {
				// A cancelled search has a newer one behind it; any other failure keeps the old results
				if (error.name === "AbortError") return
				this.results.removeAttribute("aria-busy")
				console.error(error)
			})
	}

	private show(url: string, html: string) {
		const page = new DOMParser().parseFromString(html, "text/html")
		const results = page.querySelector("[data-listing-results]")
		if (results) this.results.replaceChildren(...results.childNodes)
		this.results.removeAttribute("aria-busy")
		history.replaceState(null, "", url)
	}
}

export function wireListingSearch(): ListingSearch | null {
	const form = document.querySelector<HTMLFormElement>("[data-listing-search]")
	const results = document.querySelector<HTMLElement>("[data-listing-results]")
	return form && results ? new ListingSearch(form, results) : null
}

wireListingSearch()
