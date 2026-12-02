// Like Tally's Day Book, it opens on today; widen the dates to look further back.
//
// ERPNext 16.60 and later have a Day Book of their own, with a detailed view and the
// narration. Where it exists, this report hands over to it, so every link to the Day
// Book (the Gateway, the sidebar, Getting Started) opens the same one.
frappe.query_reports["Tally Day Book"] = {
	onload() {
		const day_book = frappe.boot.tally_setu?.day_book;
		if (day_book && day_book !== "Tally Day Book") {
			// Replace rather than add to the history, or Back would land here and
			// hand over again.
			frappe.route_flags.replace_route = true;
			frappe.set_route("query-report", day_book);
		}
	},
	filters: [
		{
			fieldname: "company",
			label: __("Company"),
			fieldtype: "Link",
			options: "Company",
			default: frappe.defaults.get_user_default("Company"),
			reqd: 1,
		},
		{
			fieldname: "from_date",
			label: __("From Date"),
			fieldtype: "Date",
			default: frappe.datetime.get_today(),
			reqd: 1,
		},
		{
			fieldname: "to_date",
			label: __("To Date"),
			fieldtype: "Date",
			default: frappe.datetime.get_today(),
			reqd: 1,
		},
		{
			fieldname: "voucher_type",
			label: __("Voucher Type"),
			fieldtype: "Select",
			options: ["", "Sales Invoice", "Purchase Invoice", "Payment Entry", "Journal Entry"],
		},
	],
};
