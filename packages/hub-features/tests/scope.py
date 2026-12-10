def current(request):
    return request.META.get("HTTP_X_SCOPE")


def choices():
    return [("a", "Alpha"), ("b", "Beta")]


def can_manage(user):
    return user.username == "boss"


def htmx_error(request, message):
    from django.http import HttpResponse

    return HttpResponse("CUSTOM:" + message, status=200)
