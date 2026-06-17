import contextvars
import logging
import uuid


_current_request_id = contextvars.ContextVar('request_id', default='')


def get_current_request_id():
    return _current_request_id.get()


class RequestIDMiddleware:
    request_header = 'HTTP_X_REQUEST_ID'
    response_header = 'X-Request-ID'

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request_id = request.META.get(self.request_header) or uuid.uuid4().hex
        request.request_id = request_id

        token = _current_request_id.set(request_id)
        try:
            response = self.get_response(request)
        finally:
            _current_request_id.reset(token)

        response[self.response_header] = request_id
        return response


class RequestIDFilter(logging.Filter):
    def filter(self, record):
        record.request_id = get_current_request_id() or '-'
        return True
