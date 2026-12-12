# E2E test benchmark

The dashboard has no unit tests. Its behaviour is tested by Playwright specs that drive a real
bench: a real browser, real HTTP, a real database. Each test must score **8 or more out of 10** on the
rubric below. A test that scores less is deleted, not kept "for coverage".

Score a new test before you open the pull request. Put the score in the review description.

## Rubric

| Axis | 0 | 1 | 2 | 3 |
|---|---|---|---|---|
| **Stakes**: what breaks for a person if this behaviour breaks? | Nothing (a page title, a layout toggle) | Navigation or a convenience | A core flow does not work | Money, access control, privacy or lost data |
| **Oracle**: how strong is the assertion? | No real assertion (`console.log`, `if (visible)`) | An element is visible | A specific, user-visible result | The stored outcome (read back from the database or after a reload), or an exact amount |
| **Realism**: is the path the one a person takes? | The test stubs the behaviour it claims to test | API only, or a stubbed dependency | Real UI against the real backend | — |
| **Determinism**: can it fail only for the right reason? | Can pass while testing nothing (`test.skip` on data, optional branches) | Reads or changes state that other specs share | Seeds what it needs, or reads only fixed seed data | — |

Maximum: 3 + 3 + 2 + 2 = 10.

Typical results:

- "The form shows a Title field": 0 + 1 + 2 + 2 = 5. Delete.
- "Submitting the form shows a success banner" with the request stubbed: 2 + 2 + 0 + 2 = 6. Delete.
- "A booking with a promo code totals ₹50": 3 + 3 + 2 + 2 = 10. Keep.

A test that clicks through a flow without checking its result, or that checks only that the
page rendered, cannot reach 8. Assert what a person or the database would see afterwards.

## Scores

Scored on 2026-12-12 against `develop` at `a52c101`. "New" marks a test that replaces deleted
unit tests.

### Kept (8 or more)

| Spec | Test | S | O | R | D | Score |
|---|---|---|---|---|---|---|
| additional-pages | a page added in the dashboard becomes a tab on the event page | 2 | 3 | 2 | 1 | 8 |
| add-host | adds a team the admin manages as a host | 2 | 2 | 2 | 2 | 8 |
| add-host | invites a host by email, then the invitee declines | 2 | 3 | 2 | 2 | 9 |
| check-in | a valid ticket opens the details modal | 2 | 2 | 2 | 2 | 8 |
| check-in | an unknown ticket surfaces the server message | 2 | 2 | 2 | 2 | 8 |
| check-in | checking in records the visit | 3 | 3 | 2 | 2 | 10 |
| check-in | a second scan the same day is refused | 3 | 2 | 2 | 2 | 9 |
| check-in | a user outside the event's team is refused | 3 | 2 | 2 | 2 | 9 |
| coupons | promo code replaces the automatic discount and removing it brings it back | 3 | 3 | 2 | 2 | 10 |
| coupons | unknown code shows an error and keeps the automatic discount | 2 | 2 | 2 | 2 | 8 |
| coupons | the hidden ticket stays off the form without a code | 3 | 2 | 2 | 2 | 9 |
| coupons | an access link shows the hidden ticket and books it | 3 | 2 | 2 | 1 | 8 |
| coupons | a typed code unlocks the ticket and a wrong code shows an error | 3 | 2 | 2 | 2 | 9 |
| coupons-dashboard | creates a promo code through the stepped drawer | 2 | 2 | 2 | 2 | 8 |
| coupons-dashboard | edits and disables a coupon | 2 | 2 | 2 | 2 | 8 |
| create-community | an onboarded host creates another community from an old create link | 2 | 2 | 2 | 2 | 8 |
| create-community | as a guest: is asked to sign in or sign up | 2 | 2 | 2 | 2 | 8 |
| create-community | as a guest: signs in from /community and lands on the create page | 2 | 2 | 2 | 2 | 8 |
| create-event | (new) creates an event that its team owns and the public can open | 2 | 3 | 2 | 2 | 9 |
| custom-forms | (new) feedback is stored against the event | 2 | 3 | 2 | 2 | 9 |
| custom-forms | (new) a talk proposal is stored with its speaker | 2 | 3 | 2 | 2 | 9 |
| custom-forms | submits a sponsorship enquiry and opens it from the success link | 2 | 3 | 2 | 2 | 9 |
| custom-forms-access | a guest gets the login prompt instead of a members-only form | 3 | 2 | 2 | 2 | 9 |
| custom-forms-access | a guest still gets an open form that does not require login | 2 | 2 | 2 | 2 | 8 |
| custom-forms-access | a closed form shows the closed notice instead of the form | 2 | 2 | 2 | 2 | 8 |
| custom-forms-access | a closed form rejects a submission over the API | 3 | 3 | 1 | 2 | 9 |
| custom-forms-access | booking and attendee answers are stored where each form keeps them | 3 | 3 | 2 | 2 | 10 |
| event-booking | adding a ticket adds an attendee | 2 | 2 | 2 | 2 | 8 |
| event-booking | a missing attendee name blocks Continue | 2 | 2 | 2 | 2 | 8 |
| event-communications | sends a message to the guests and lists it | 2 | 2 | 2 | 2 | 8 |
| event-communications | sets the team's reply-to address | 1 | 3 | 2 | 2 | 8 |
| event-proposal | (new) a signed-in host's proposal is stored for review | 2 | 3 | 2 | 2 | 9 |
| event-proposal | shows not found while proposals are disabled | 3 | 2 | 2 | 1 | 8 |
| event-proposal | does not expose internal fields in the form data | 3 | 3 | 1 | 2 | 9 |
| event-proposal | a guest gets the login prompt once guest proposals are off | 3 | 2 | 2 | 1 | 8 |
| form-builder | renaming a question in the builder shows on the public form | 2 | 3 | 2 | 2 | 9 |
| form-builder | questions added, dragged and deleted in the builder save in order | 2 | 3 | 2 | 2 | 9 |
| form-builder | a rule built in the Logic tab shows a question only for the chosen answer | 2 | 3 | 2 | 2 | 9 |
| form-builder | settings change the public form's button and confirmation | 2 | 3 | 2 | 2 | 9 |
| guest-booking | guest details fill the first ticket and the buyer | 2 | 2 | 2 | 2 | 8 |
| guest-booking | guest booking without OTP | 3 | 2 | 2 | 2 | 9 |
| guest-booking | guest booking with Email OTP | 3 | 2 | 2 | 2 | 9 |
| guest-booking | guest booking with Phone OTP | 3 | 2 | 2 | 2 | 9 |
| guest-booking | guest phone field rejects a number of the wrong length | 2 | 2 | 2 | 2 | 8 |
| guest-export | (new) defuses formulas and quotes every cell | 3 | 3 | 2 | 2 | 10 |
| language | switching language stores a cookie instead of calling the account API | 2 | 3 | 2 | 2 | 9 |
| language | the chosen language survives a fresh page load | 2 | 2 | 2 | 2 | 8 |
| language | ?lang pins the language and disappears from the URL | 1 | 3 | 2 | 2 | 8 |
| language | an unknown ?lang value is never written to the cookie | 2 | 3 | 2 | 2 | 9 |
| language | ?lang does not rewrite a saved language preference | 2 | 2 | 2 | 2 | 8 |
| login-modal | email/password login via modal | 3 | 2 | 2 | 2 | 9 |
| login-modal | shows error for invalid credentials | 2 | 2 | 2 | 2 | 8 |
| manage-event | saves an edit, offering Save only once something changed | 2 | 3 | 2 | 1 | 8 |
| manage-event | converts to virtual with a meeting link, then back | 3 | 3 | 2 | 2 | 10 |
| manage-event | reports whether a typed route is free | 2 | 2 | 2 | 2 | 8 |
| manage-event | lists the event's guests | 2 | 3 | 2 | 2 | 9 |
| manage-event | checks a guest in and out from the drawer | 3 | 2 | 2 | 2 | 9 |
| manage-event | narrows the guest list by search | 2 | 2 | 2 | 2 | 8 |
| manage-event-details | keeps edits through a trip to another section, and drops them on discard | 3 | 2 | 2 | 2 | 9 |
| manage-event-details | warns on reload, and drops the draft once the warning is accepted | 3 | 2 | 2 | 2 | 9 |
| manage-event-details | drops the draft once the edits are saved | 2 | 2 | 2 | 2 | 8 |
| manage-event-details | adds a link that the event page then shows | 2 | 3 | 2 | 2 | 9 |
| manage-event-details | refuses an address that is not a web address | 2 | 2 | 2 | 2 | 8 |
| manage-event-details | asks for team tax details before tax can be turned on | 3 | 2 | 2 | 2 | 9 |
| manage-event-details | turns tax on with the organiser paying | 3 | 3 | 2 | 2 | 10 |
| manage-event-details | refuses a tax rate above 100 | 3 | 3 | 2 | 2 | 10 |
| manage-event-details | asks before leaving with unsaved tax changes | 2 | 2 | 2 | 2 | 8 |
| my-sponsorships | lists the enquiry and offers payment once it is approved | 2 | 2 | 2 | 2 | 8 |
| my-sponsorships | withdraws an enquiry | 2 | 2 | 2 | 2 | 8 |
| my-sponsorships | a plain user opens their own enquiry and replaces its logo | 3 | 3 | 2 | 2 | 10 |
| offline-payment | complete booking with offline payment | 3 | 2 | 2 | 2 | 9 |
| offline-payment | offline payment dialog shows amount | 2 | 2 | 2 | 2 | 8 |
| offline-check-in | (new) a check-in made offline reaches the server on reconnect | 3 | 3 | 2 | 2 | 10 |
| onboarding | ends with a create-event link that selects the personal team | 2 | 2 | 2 | 2 | 8 |
| onboarding | creates a community and offers its page | 2 | 2 | 2 | 2 | 8 |
| public-pages | (new) an unpublished event stays hidden from guests and the sitemap | 3 | 3 | 2 | 2 | 10 |
| public-pages | (new) a published event page carries its title in the link preview | 2 | 3 | 2 | 2 | 9 |
| registration-requests | guest requests a free ticket, the organizer approves it, and the booking is confirmed | 3 | 3 | 2 | 2 | 10 |
| registration-requests | approving a paid request offers Pay now, which leads to payment | 3 | 3 | 1 | 2 | 9 |
| tax-inclusive | should show tax as inclusive with correct amounts | 3 | 3 | 2 | 1 | 9 |
| tax-inclusive | should show tax as exclusive with increased total | 3 | 2 | 2 | 1 | 8 |
| telemetry | sends a pageview with the route pattern, never the real url | 3 | 3 | 1 | 2 | 9 |
| telemetry | sends nothing when telemetry is off | 3 | 2 | 1 | 2 | 8 |
| telemetry | as a guest: does not load telemetry at all | 3 | 2 | 1 | 2 | 8 |
| tenant-isolation | (new) a user outside the team can neither list nor open its tickets and bookings | 3 | 3 | 2 | 2 | 10 |
| tenant-isolation | (new) an attendee reads their own ticket but cannot change it | 3 | 3 | 2 | 2 | 10 |
| ticket-currency | switching currency drops tickets it doesn't sell, with undo | 3 | 3 | 2 | 2 | 10 |
| ticket-holds | parallel bookings never sell more tickets than the capacity | 3 | 3 | 2 | 2 | 10 |
| ticket-holds | parallel holds never hold more tickets than the capacity | 3 | 3 | 2 | 2 | 10 |
| ticket-holds | holds the picked tickets and releases them on leaving | 3 | 3 | 2 | 2 | 10 |
| ticket-holds | shows an expired hold and holds again | 2 | 2 | 2 | 2 | 8 |
| ticket-holds | a booking turns the hold into a ticket | 3 | 3 | 2 | 2 | 10 |
| ticket-holds | the booking form returns once another person's hold is released | 2 | 2 | 2 | 2 | 8 |
| ticket-holds | the event page shows the tickets as reserved | 2 | 2 | 2 | 2 | 8 |
| tickets | saves a changed add-on | 2 | 3 | 2 | 2 | 9 |
| tickets | transfers a ticket to a new attendee | 3 | 3 | 2 | 2 | 10 |
| tickets | requests a cancellation from the booking receipt | 3 | 3 | 2 | 2 | 10 |
| user-settings | saves a new first name and updates the sidebar | 2 | 2 | 2 | 2 | 8 |
| user-settings | keeps a saved bio across a reload | 1 | 3 | 2 | 2 | 8 |
| user-settings | lists the user's teams and opens one to manage | 2 | 2 | 2 | 2 | 8 |

### Deleted (less than 8)

| Spec | Test | Score | Why |
|---|---|---|---|
| account-redirects | open the linked proposal in its drawer | 7 | Legacy link redirect only |
| account-redirects | open the linked ticket's event drawer | 7 | Legacy link redirect only |
| add-host | offers a collaborator when nothing matches | 6 | Empty state only |
| add-host | hides manual entry while the team flag is off | 5 | Asserts an absent button |
| auth | should access buzz when authenticated | 6 | Covered by every signed-in spec |
| auth | should verify session via API | 5 | Tests the setup, not the app |
| auth | should login via UI | 7 | Asserts only the URL; login-modal checks the result |
| auth | should show error for invalid credentials | 7 | Asserts only the URL |
| auth | should show login button when not authenticated | 6 | Visibility only |
| check-in | front-desk user reaches the scanner | 6 | Every other check-in test reaches it |
| create-community | Back returns to the page the create button was on | 6 | Navigation only |
| create-event | offers a title and a way to save | 7 | Never creates an event; replaced |
| custom-forms | 18 "should display …" / "should fill …" tests | 3–6 | Visibility only, optional `if` branches, or `console.log` in place of an assertion |
| custom-forms | should stay on form when submitting without required company logo | 7 | Asserts only that the form is still there |
| custom-forms-access | should show not found for nonexistent event | 7 | Not-found page only |
| custom-forms-access | should return error for invalid form route via API | 5 | Any error passes |
| custom-forms-access | should show not found for valid event but invalid form route | 7 | Not-found page only |
| custom-forms-access | logged-in user gets the form | 7 | Visibility only |
| custom-forms-access | gets the public sponsorship form with a Contact Email field | 6 | Visibility only |
| custom-forms-access | renamed and hidden core fields and the custom confirmation show on the booking page | 7 | Edits registration forms that parallel specs read |
| event-booking | shows tickets with a quantity picker first | 5 | Visibility only |
| event-booking | fills attendee details and selects add-ons | 4 | Add-on branch is optional; asserts only typed input |
| event-cards | switches between the timeline and cards, and keeps the choice | 6 | Layout preference |
| event-cards | opens the event drawer from anywhere on the card | 5 | Visibility only |
| event-proposal | should display the proposal form / banner title / title field / submit button | 5–6 | Visibility only |
| event-proposal | should fill and submit a proposal | 4 | `console.log` in place of an assertion; replaced |
| event-proposal | should show success banner after submission | 6 | Stubs the submission it claims to test |
| event-proposal | should return error via API when proposals are disabled | 6 | Any error passes |
| event-proposal | should return form data with expected shape | 5 | Shape only |
| event-proposal | guest sees the form while guest proposals are allowed | 7 | Visibility only |
| event-transactions | the sidebar offers Transactions after Payments | 6 | Navigation only |
| event-transactions | lists transactions a page at a time, or says there are none yet | 4 | `test.skip` when the seed has no rows, which is always in CI |
| event-transactions | a ?booking= link opens that transaction in the drawer | 4 | `test.skip` when the seed has no paid booking |
| form-builder | registration edits attendee and booking questions, with ticket-type chips | 6 | Saves nothing |
| form-builder | registration settings hold the confirmation and link preview, and the form is reachable | 6 | Visibility only |
| form-builder | on a phone: fields are added from a sheet and open their settings from the card menu | 6 | Saves nothing |
| form-builder | event settings list the feedback form and open it in the builder | 5 | Navigation only |
| manage-access | all 7 tests | 5–7 | Routing and sidebar visibility, not access control |
| manage-event | opens the event on its overview, with details one click away | 5 | Navigation only |
| manage-event | shows the event's public address beside its name | 5 | Visibility only |
| manage-event | swaps the sidebar for the event's own destinations | 5 | Navigation only |
| manage-event | moves between sections | 5 | Navigation only |
| manage-event | leaves the workspace through the back button | 5 | Navigation only |
| manage-event | keeps the registration state beside the tickets | 5 | Visibility only |
| manage-event | opens a linked guest the filtered list leaves out | 7 | Deep link only |
| manage-event-details | scrolls to and highlights the linked note | 7 | Deep link only |
| my-sponsorships | opens the linked enquiry in its drawer | 7 | Deep link only |
| my-sponsorships | celebrates a paid enquiry on the way back from the payment page | 7 | Reads a query flag only |
| offline-payment | can cancel offline payment dialog | 5 | Dialog closes |
| onboarding | skips the fork and lands on the attendee done step | 7 | Copy only |
| page-titles | all 3 tests | 4–6 | Document titles |
| sponsor-tags | creates a tag from the drawer and shows it on the card | 7 | Labels only |
| sponsor-tags | filters the sponsor list by tag | 7 | Labels only |
| tickets | a ticket link opens the drawer on its event | 7 | Deep link only |
| tickets | an event link opens the drawer | 6 | Deep link only |
| user-settings | opens the profile tab on the session user | 7 | Reads values only |
| user-settings | emails a password reset link | 5 | Stubs the reset it claims to test |
| user-settings | searches the roster of a team | 7 | Client-side filter |
| user-settings | on a phone: drills from the tab list into a panel and back | 6 | Navigation only |

### Unit tests

The 46 TypeScript unit tests in the dashboard (`dashboard/src/**/*.test.ts` and
`buzz/public/js/time_left.test.ts`) were deleted. Each one tested a helper in isolation; the
behaviour a person sees is now covered end to end:

| Helpers | Covered by |
|---|---|
| `csv` | `guest-export` (new) |
| `offlineCheckIn` | `offline-check-in` (new) |
| `approvalMode`, `registrationRequest`, `requestStatus` | `registration-requests` |
| `couponForm`, `couponLabels`, `couponPreview` | `coupons`, `coupons-dashboard` |
| `eventLinks`, `eventUrl`, `formDraft` | `manage-event-details`, `create-event` |
| `formLogic` | `form-builder`, `custom-forms` |
| `loginRedirect`, `signupRedirect`, `bookingSuccessRedirect` | `create-community`, `login-modal`, `event-booking` |
| `phone` | `guest-booking` |
| `teamRoles`, `teamRoster` | `user-settings` |
| `language`, `telemetry` | `language`, `telemetry` |
| `proposalActions` | `event-proposal`, `custom-forms` |

Not covered by a spec of their own (22 files). Most format a label, a date or a layout, and
the flows above render them without checking their exact output: `checklistEvents`,
`enquiryStatus`, `eventBanner`, `eventDates`, `eventGroups`, `eventSections`,
`eventTeamOptions`, `imageCrop`, `invites`, `managerNavigation`, `paletteQuery`, `serverError`,
`speakerByline`, `ticketBarcode`, `ticketTypeForm`, `timeZones`, `timelineTabs`,
`transactionStatus`, `transactionSummary`, `useRowSelection`, `zoomCategory` and
`time_left.js`. Three gaps matter more:

- `ticketQr` (a ticket URL read from a QR code). The scanner reads it only from the camera, and
  a faked camera feed would make the spec fragile.
- `requestQueue` (letting the next guests in from a waitlist).
- `transactionBreakdown` (the amounts shown for one transaction).

The Python tests (`buzz/**/test_*.py`) are not part of this benchmark and were kept. They run
against a real database through the real controllers, so they need their own audit.
