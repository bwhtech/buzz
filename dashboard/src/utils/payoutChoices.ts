export interface PayoutChoice {
	value: string
	label: string
	description: string
	icon: string
	// A design token colour, shown on hover and once picked.
	hue: string
}

/** Values mirror BusinessType in bwh_payments. */
export const payoutBusinessTypes = (): PayoutChoice[] => [
	{
		value: "individual",
		label: __("Individual"),
		description: __("Just you"),
		icon: "lucide-user",
		hue: "blue",
	},
	{
		value: "proprietorship",
		label: __("Proprietorship"),
		description: __("You own the business alone"),
		icon: "lucide-store",
		hue: "orange",
	},
	{
		value: "partnership",
		label: __("Partnership"),
		description: __("You own it with partners"),
		icon: "lucide-handshake",
		hue: "teal",
	},
	{
		value: "llp",
		label: __("LLP"),
		description: __("Limited liability partnership"),
		icon: "lucide-users",
		hue: "cyan",
	},
	{
		value: "private_limited",
		label: __("Private limited"),
		description: __("Pvt. Ltd. company"),
		icon: "lucide-building-2",
		hue: "violet",
	},
	{
		value: "public_limited",
		label: __("Public limited"),
		description: __("Ltd. company"),
		icon: "lucide-landmark",
		hue: "amber",
	},
	{
		value: "trust",
		label: __("Trust"),
		description: __("Registered trust"),
		icon: "lucide-shield",
		hue: "green",
	},
	{
		value: "society",
		label: __("Society"),
		description: __("Registered society or club"),
		icon: "lucide-users-round",
		hue: "pink",
	},
	{
		value: "ngo",
		label: __("NGO"),
		description: __("Registered non-profit"),
		icon: "lucide-heart-handshake",
		hue: "orange",
	},
	{
		value: "educational_institutes",
		label: __("Educational institute"),
		description: __("School, college or university"),
		icon: "lucide-graduation-cap",
		hue: "blue",
	},
]

/** Values are `category/subcategory` pairs from Razorpay's own list. */
export const payoutCategories = (): PayoutChoice[] => [
	{
		value: "media_and_entertainment/ticketing",
		label: __("Ticketed events"),
		description: __("Concerts, shows and festivals"),
		icon: "lucide-ticket",
		hue: "violet",
	},
	{
		value: "services/event_planning",
		label: __("Events for clients"),
		description: __("You plan events for others"),
		icon: "lucide-clipboard-list",
		hue: "orange",
	},
	{
		value: "social/associations_and_membership",
		label: __("Community or club"),
		description: __("Meetups and member events"),
		icon: "lucide-users-round",
		hue: "teal",
	},
	{
		value: "social/professional_network",
		label: __("Professional network"),
		description: __("Conferences and networking"),
		icon: "lucide-briefcase",
		hue: "blue",
	},
	{
		value: "education/college",
		label: __("College"),
		description: __("Campus fests and workshops"),
		icon: "lucide-graduation-cap",
		hue: "amber",
	},
	{
		value: "not_for_profit/charity",
		label: __("Charity"),
		description: __("Fundraisers and causes"),
		icon: "lucide-heart-handshake",
		hue: "pink",
	},
]

export const indianStates = [
	"Andaman and Nicobar Islands",
	"Andhra Pradesh",
	"Arunachal Pradesh",
	"Assam",
	"Bihar",
	"Chandigarh",
	"Chhattisgarh",
	"Dadra and Nagar Haveli and Daman and Diu",
	"Delhi",
	"Goa",
	"Gujarat",
	"Haryana",
	"Himachal Pradesh",
	"Jammu and Kashmir",
	"Jharkhand",
	"Karnataka",
	"Kerala",
	"Ladakh",
	"Lakshadweep",
	"Madhya Pradesh",
	"Maharashtra",
	"Manipur",
	"Meghalaya",
	"Mizoram",
	"Nagaland",
	"Odisha",
	"Puducherry",
	"Punjab",
	"Rajasthan",
	"Sikkim",
	"Tamil Nadu",
	"Telangana",
	"Tripura",
	"Uttar Pradesh",
	"Uttarakhand",
	"West Bengal",
]
