from hub_features.releases.registry import Feature

FEATURES = [
    Feature("pub", "Công khai", ("public_page",), "public"),
    Feature("labs", "Thử nghiệm", ("dev_page", "dev_popup")),
    Feature("trial", "Chạy thử", ("pilot_page",)),
    Feature("beta_report", "Beta report", ("nav_beta",)),
]
CORE_URLS = {
    "core_page", "login", "menu_page", "nav_orders", "nav_exports", "nav_labels", "nav_customers",
    "nav_inventory", "nav_settings", "nav_profile", "hub_features_nav:guide", "nav_page",
}
