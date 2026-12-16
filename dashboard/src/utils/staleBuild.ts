// A deploy replaces the dashboard's hashed chunks, so a tab opened before it cannot load the
// pages and components it has not used yet. Loading the page again picks up the new build.

const RELOADED_AT = "buzz:stale-build-reload"
// Chromium, Safari, Firefox, then Vite's own CSS preload error.
const CHUNK_ERROR =
	/Failed to fetch dynamically imported module|Importing a module script failed|error loading dynamically imported module|Unable to preload CSS/

export function isStaleBuildError(error: unknown) {
	return error instanceof Error && CHUNK_ERROR.test(error.message)
}

// At most once in ten seconds, so a chunk that is really missing shows its error, not a loop.
export function reloadForNewBuild(href = window.location.href) {
	const last = Number(sessionStorage.getItem(RELOADED_AT))
	if (Date.now() - last < 10_000) return
	sessionStorage.setItem(RELOADED_AT, String(Date.now()))
	window.location.assign(href)
}
