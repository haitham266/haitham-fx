"""Keep credential-bearing HTTP URLs out of application logs."""
import logging


def quiet_http_logging() -> None:
    # HTTPX INFO records include full request URLs, including provider API keys.
    # HTTP core DEBUG traces can contain request headers. Neither is needed in production.
    for name in ("httpx", "httpcore"):
        logging.getLogger(name).setLevel(logging.WARNING)
