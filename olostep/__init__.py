# Core clients
# Error hierarchy
from . import errors
from .clients.async_client import AsyncOlostep
from .clients.sync_client import Olostep
from .config import VERSION as __version__
from .errors import (
    ErrorFieldDetail,
    ErrorResponse,
    OlostepServerError_Conflict,
    OlostepServerError_RateLimitExceeded,
    OlostepServerError_ResourceGone,
    OlostepServerError_UnprocessableEntity,
)

# Stateful result objects
from .frontend.client_state import (
    BatchItemResult,
    Crawl,
    CrawlInfo,
    CrawlPage,
    MonitorDeleteResult,
    MonitorEventResult,
    MonitorListResult,
    MonitorResult,
    ScrapeResult,
    Sitemap,
    WebhookDeleteResult,
    WebhookDeliveryListResult,
    WebhookDeliveryResult,
    WebhookListResult,
    WebhookResult,
)

# Type system
from .models.common import (
    Country,
    MetadataInput,
    MetadataUpdateInput,
    MetadataValue,
)
from .models.request import (
    ClickAction,
    FillInputAction,
    Format,
    LinksOnPage,
    LLMExtract,
    Parser,
    RetrieveFormat,
    ScrapeStorage,
    ScreenSize,
    ScrollAction,
    SearchCategory,
    Transformer,
    WaitAction,
)

# Configuration
from .retry_strategy import RetryStrategy

# Get all error classes dynamically and expose on package for "from olostep import Olostep_BaseError"
_error_classes = [
    name for name in dir(errors) if not name.startswith("_") and name.endswith("Error")
]
for _name in _error_classes:
    globals()[_name] = getattr(errors, _name)

__all__ = [
    # Clients
    "AsyncOlostep",
    "Olostep",
    # Configuration
    "RetryStrategy",
    # Result objects
    "ScrapeResult",
    "BatchItemResult",
    "CrawlPage",
    "Crawl",
    "CrawlInfo",
    "Sitemap",
    "WebhookResult",
    "WebhookDeleteResult",
    "WebhookDeliveryResult",
    "WebhookDeliveryListResult",
    "WebhookListResult",
    "MonitorResult",
    "MonitorListResult",
    "MonitorEventResult",
    "MonitorDeleteResult",
    # Types
    "Format",
    "Country",
    "MetadataValue",
    "MetadataInput",
    "MetadataUpdateInput",
    "RetrieveFormat",
    "WaitAction",
    "ClickAction",
    "FillInputAction",
    "ScrollAction",
    "Parser",
    "LLMExtract",
    "LinksOnPage",
    "ScrapeStorage",
    "ScreenSize",
    "SearchCategory",
    "Transformer",
    # Error types and classes
    "ErrorFieldDetail",
    "ErrorResponse",
    "OlostepServerError_Conflict",
    "OlostepServerError_RateLimitExceeded",
    "OlostepServerError_ResourceGone",
    "OlostepServerError_UnprocessableEntity",
    *_error_classes,
    # Version
    "__version__",
]
