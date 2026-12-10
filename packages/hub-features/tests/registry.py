from hub_features.releases.registry import Feature

FEATURES = [
    Feature("pub", "Công khai", ("public_page",), "public"),
    Feature("labs", "Thử nghiệm", ("dev_page", "dev_popup")),
    Feature("trial", "Chạy thử", ("pilot_page",)),
]
CORE_URLS = {"core_page", "login", "menu_page"}
