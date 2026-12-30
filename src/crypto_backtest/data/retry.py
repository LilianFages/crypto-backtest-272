"""Decorator used for the requests to the APIs."""

import functools
import time
from collections.abc import Callable


def retry(error_type: type[Exception], attempts: int, wait: float) -> Callable:
    """Call the function again when it raises error_type.

    :param error_type: other errors are raised immediately
    :param attempts: maximum number of calls
    :param wait: seconds between two calls
    """
    def decorator(func):
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            for _ in range(attempts - 1):
                try:
                    return func(*args, **kwargs)
                except error_type:
                    time.sleep(wait)
            return func(*args, **kwargs)  # Last attempt: the error is not caught.
        return wrapper
    return decorator
