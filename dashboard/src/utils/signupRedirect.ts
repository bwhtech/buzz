const BOOKING_PATH = "/b/register/"
const NEW_COMMUNITY_PATH = "/b/communities/new"

// Where a new account lands after verifying its email or finishing social login. Existing
// users pass through onboarding, which sends them straight on. Booking stays uninterrupted, so
// onboarding waits for the next dashboard visit; everywhere else onboarding comes first
// and then returns the user to the page they signed up on. Signing up to create a community
// creates it in onboarding, so nothing sends them back to make a second one.
export function signupRedirect({
	pathname,
	search,
}: {
	pathname: string
	search: string
}): Record<string, string> {
	const here = pathname + search
	if (pathname.startsWith(BOOKING_PATH)) return { redirect_to: here, skip_onboarding: "1" }
	if (pathname === NEW_COMMUNITY_PATH) return { redirect_to: "/b/onboarding?choice=community" }
	return { redirect_to: `/b/onboarding?redirect-to=${encodeURIComponent(here)}` }
}
