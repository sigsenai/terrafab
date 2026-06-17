import re

# Terrafab HTML API pages (including map views) may be embedded in the Playground.
MAP_HTML_PATH = re.compile(
    r'^/(?:api/v\d+(?:/boundaries)?/)?(?:point|postcode|area|areas|nearest|playground)'
)


class HtmlFrameOptionsMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        content_type = response.get('Content-Type', '')
        if 'html' in content_type and MAP_HTML_PATH.match(request.path):
            response['X-Frame-Options'] = 'SAMEORIGIN'
        return response
