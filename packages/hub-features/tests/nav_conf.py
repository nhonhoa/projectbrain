"""Generic shop / inventory navigation used by the nav tests."""


def allowed(request):
    """Codes come from the ``X-Codes`` request header (comma separated)."""
    return {c for c in request.META.get("HTTP_X_CODES", "").split(",") if c}


MENU = (
    {
        "label": "Sales", "icon": "bi bi-cart", "children": (
            {
                "label": "Orders", "menu_label": "Order list", "icon": "bi bi-receipt",
                "url_name": "nav_orders", "feature": "orders.view",
                "brief": "List and search customer orders.",
                "desc": "Open an order, follow its status and print the invoice. Filter by date or customer.",
                "keywords": ("order", "purchase", "invoice"),
                "children": (
                    {
                        "label": "Order exports", "icon": "bi bi-download", "url_name": "nav_exports",
                        "feature": "orders.export", "brief": "Export orders to a spreadsheet.",
                        "desc": "Download the orders of a period as a spreadsheet.",
                        "keywords": ("export", "download"),
                    },
                    {
                        "label": "Packing labels", "url_name": "nav_labels", "feature": "orders.view",
                        "gate": "orders.print", "brief": "Print packing labels.",
                        "desc": "Print shipping labels for orders ready to pack.",
                        "keywords": ("label", "shipping"),
                    },
                ),
            },
            {
                "label": "Customers", "icon": "bi bi-people", "url_name": "nav_customers", "feature": None,
                "divider": True, "brief": "Customer directory.",
                "desc": "Every signed-in user may look customers up.", "keywords": ("client", "buyer"),
            },
        ),
    },
    {
        "label": "Stock", "icon": "bi bi-box", "children": (
            {
                "label": "Inventory", "url_name": "nav_inventory", "feature": "stock.view",
                "brief": "Current stock per warehouse.",
                "desc": "Stock levels, reorder points and movements.", "keywords": ("stock", "warehouse"),
            },
            {
                "label": "Beta report", "url_name": "nav_beta", "feature": "stock.view",
                "brief": "Experimental stock report.", "desc": "A report that is not released yet.",
                "keywords": ("beta", "report"),
            },
        ),
    },
    {
        "label": "Admin", "icon": "bi bi-gear", "children": (
            {
                "label": "Settings", "url_name": "nav_settings", "feature": "admin.settings",
                "brief": "Shop settings.", "desc": "Change shop name, taxes and payment options.",
                "keywords": ("config", "tax"),
            },
        ),
    },
)

EXTRA_PAGES = {
    "label": "Account", "icon": "bi bi-person", "children": (
        {
            "label": "Profile", "url_name": "nav_profile", "feature": None,
            "brief": "Your profile.", "desc": "Change your name and password.", "keywords": ("password",),
        },
    ),
}

PERMISSIONS = {
    "orders.view": {"url_names": ["nav_orders", "nav_labels"], "label": "View orders"},
    "orders.export": ["nav_exports"],
    "orders.print": {"url_names": []},
    "stock.view": ["nav_inventory", "nav_beta"],
    "admin.settings": ["nav_settings"],
}

PUBLIC_URL_NAMES = {"nav_customers", "nav_profile"}


def forbidden_view(request, url_name, codes):
    from django.http import HttpResponse

    return HttpResponse(f"{url_name}:{','.join(codes)}", status=418)
