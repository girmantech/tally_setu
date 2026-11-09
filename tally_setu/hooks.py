app_name = "tally_setu"
app_title = "Tally Setu"
app_publisher = "Girish Budhwani"
app_description = "Tally-style keyboard voucher entry for ERPNext"
app_email = "girishiitj@gmail.com"
app_license = "mit"

# Apps
# ------------------

required_apps = ["erpnext"]

# Each item in the list will be shown as an app in the apps page.
# Frappe 16's home screen lists only apps that declare this hook; without it the app, and the
# Tally Setu workspace inside it, has no tile. The tile opens the Gateway of Tally workspace.
add_to_apps_screen = [
	{
		"name": "tally_setu",
		"logo": "/assets/tally_setu/images/tally-setu.svg",
		"title": "Tally Setu",
		"route": "/desk/tally-setu",
	}
]

# Includes in <head>
# ------------------

# include js, css files in header of desk.html
app_include_css = ["/assets/tally_setu/css/gateway.css"]
app_include_js = ["tally_setu.bundle.js"]

# Boot
# ------------------
# Adds frappe.boot.tally_setu (resolved keyboard shortcuts) to the Desk's boot data
boot_session = "tally_setu.boot.boot_session"

# Fixtures
# ------------------
# Property Setters that add Tally-mapping help text to standard ERPNext fields
# (Customer, Item, Payment Entry, etc.) — see tally_setu/fixtures/property_setter.json
fixtures = [{"doctype": "Property Setter", "filters": [["module", "=", "Tally Setu"]]}]

# include js, css files in header of web template
# web_include_css = "/assets/tally_setu/css/tally_setu.css"
# web_include_js = "/assets/tally_setu/js/tally_setu.js"

# include custom scss in every website theme (without file extension ".scss")
# website_theme_scss = "tally_setu/public/scss/website"

# include js, css files in header of web form
# webform_include_js = {"doctype": "public/js/doctype.js"}
# webform_include_css = {"doctype": "public/css/doctype.css"}

# include js in page
# page_js = {"page" : "public/js/file.js"}

# include js in doctype views
# doctype_js = {"doctype" : "public/js/doctype.js"}
# doctype_list_js = {"doctype" : "public/js/doctype_list.js"}
# doctype_tree_js = {"doctype" : "public/js/doctype_tree.js"}
# doctype_calendar_js = {"doctype" : "public/js/doctype_calendar.js"}

# Svg Icons
# ------------------
# include app icons in desk
# app_include_icons = "tally_setu/public/icons.svg"

# Home Pages
# ----------

# application home page (will override Website Settings)
# home_page = "login"

# website user home page (by Role)
# role_home_page = {
# 	"Role": "home_page"
# }

# Generators
# ----------

# automatically create page for each record of this doctype
# website_generators = ["Web Page"]

# automatically load and sync documents of this doctype from downstream apps
# importable_doctypes = [doctype_1]

# Jinja
# ----------

# add methods and filters to jinja environment
# jinja = {
# 	"methods": "tally_setu.utils.jinja_methods",
# 	"filters": "tally_setu.utils.jinja_filters"
# }

# Installation
# ------------

# before_install = "tally_setu.install.before_install"
after_install = "tally_setu.install.ensure_settings_rows"
after_migrate = "tally_setu.install.ensure_settings_rows"

# Uninstallation
# ------------

# before_uninstall = "tally_setu.uninstall.before_uninstall"
# after_uninstall = "tally_setu.uninstall.after_uninstall"

# Integration Setup
# ------------------
# To set up dependencies/integrations with other apps
# Name of the app being installed is passed as an argument

# before_app_install = "tally_setu.utils.before_app_install"
# after_app_install = "tally_setu.utils.after_app_install"

# Integration Cleanup
# -------------------
# To clean up dependencies/integrations with other apps
# Name of the app being uninstalled is passed as an argument

# before_app_uninstall = "tally_setu.utils.before_app_uninstall"
# after_app_uninstall = "tally_setu.utils.after_app_uninstall"

# Build
# ------------------
# To hook into the build process

# after_build = "tally_setu.build.after_build"

# Desk Notifications
# ------------------
# See frappe.core.notifications.get_notification_config

# notification_config = "tally_setu.notifications.get_notification_config"

# Permissions
# -----------
# Permissions evaluated in scripted ways

# permission_query_conditions = {
# 	"Event": "frappe.desk.doctype.event.event.get_permission_query_conditions",
# }
#
# has_permission = {
# 	"Event": "frappe.desk.doctype.event.event.has_permission",
# }

# Document Events
# ---------------
# Hook on document methods and events

# doc_events = {
# 	"*": {
# 		"on_update": "method",
# 		"on_cancel": "method",
# 		"on_trash": "method"
# 	}
# }

# Scheduled Tasks
# ---------------

# scheduler_events = {
# 	"all": [
# 		"tally_setu.tasks.all"
# 	],
# 	"daily": [
# 		"tally_setu.tasks.daily"
# 	],
# 	"hourly": [
# 		"tally_setu.tasks.hourly"
# 	],
# 	"weekly": [
# 		"tally_setu.tasks.weekly"
# 	],
# 	"monthly": [
# 		"tally_setu.tasks.monthly"
# 	],
# }

# Testing
# -------

# before_tests = "tally_setu.install.before_tests"

# Extend DocType Class
# ------------------------------
#
# Specify custom mixins to extend the standard doctype controller.
# extend_doctype_class = {
# 	"Task": "tally_setu.custom.task.CustomTaskMixin"
# }

# Overriding Methods
# ------------------------------
#
# override_whitelisted_methods = {
# 	"frappe.desk.doctype.event.event.get_events": "tally_setu.event.get_events"
# }
#
# each overriding function accepts a `data` argument;
# generated from the base implementation of the doctype dashboard,
# along with any modifications made in other Frappe apps
# override_doctype_dashboards = {
# 	"Task": "tally_setu.task.get_dashboard_data"
# }

# exempt linked doctypes from being automatically cancelled
#
# auto_cancel_exempted_doctypes = ["Auto Repeat"]

# Ignore links to specified DocTypes when deleting documents
# -----------------------------------------------------------

# ignore_links_on_delete = ["Communication", "ToDo"]

# Request Events
# ----------------
# before_request = ["tally_setu.utils.before_request"]
# after_request = ["tally_setu.utils.after_request"]

# Job Events
# ----------
# before_job = ["tally_setu.utils.before_job"]
# after_job = ["tally_setu.utils.after_job"]

# User Data Protection
# --------------------

# user_data_fields = [
# 	{
# 		"doctype": "{doctype_1}",
# 		"filter_by": "{filter_by}",
# 		"redact_fields": ["{field_1}", "{field_2}"],
# 		"partial": 1,
# 	},
# 	{
# 		"doctype": "{doctype_2}",
# 		"filter_by": "{filter_by}",
# 		"partial": 1,
# 	},
# 	{
# 		"doctype": "{doctype_3}",
# 		"strict": False,
# 	},
# 	{
# 		"doctype": "{doctype_4}"
# 	}
# ]

# Authentication and authorization
# --------------------------------

# auth_hooks = [
# 	"tally_setu.auth.validate"
# ]

# Automatically update python controller files with type annotations for this app.
# export_python_type_annotations = True

# default_log_clearing_doctypes = {
# 	"Logging DocType Name": 30  # days to retain logs
# }

# Translation
# ------------
# List of apps whose translatable strings should be excluded from this app's translations.
# ignore_translatable_strings_from = []
