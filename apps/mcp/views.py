from django.shortcuts import render


def connect(request):
    return render(
        request,
        "mcp/connect.html",
        {
            "mcp_url": request.build_absolute_uri("/mcp"),
            "allow_http": not request.is_secure(),
        },
    )
