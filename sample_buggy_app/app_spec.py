"""
Declarative definition of the sample buggy app: its clean source, its innocuous
"decoy" commits, and the bugs we deliberately inject.

build_repo.py turns this into a real git repository with real history.

Design notes that matter for the evaluation to be meaningful:
- Bug commit messages read like ordinary work. Nothing says "bug" or "inject",
  so the agent cannot cheat by grepping the log.
- Decoy commits touch the SAME files as the bugs and land AFTER them, so the
  naive "most recent commit touching this file" baseline is genuinely wrong
  much of the time.
"""

# ---------------------------------------------------------------------------
# Baseline: the app in its correct, working state.
# ---------------------------------------------------------------------------

BASELINE_FILES: dict[str, str] = {
    "README.md": """# shopfast

A small multi-service commerce backend.

Services:
- `orders`   - cart totals and order listings
- `payments` - charging and refunds
- `users`    - sessions and profiles
- `common`   - shared config and cache
""",
    "orders/__init__.py": "",
    "orders/checkout.py": '''"""Cart total calculation for the orders service."""
from decimal import Decimal


def calculate_total(cart):
    """Sum the line items in a cart.

    An absent cart is normal (expired session, first visit), so it is treated
    as an empty basket rather than an error.
    """
    if cart is None:
        return Decimal("0")
    return sum(item.price * item.quantity for item in cart.items)


def apply_discount(total, percent):
    if percent < 0 or percent > 100:
        raise ValueError("percent must be between 0 and 100")
    return total * (Decimal(100 - percent) / Decimal(100))
''',
    "orders/pagination.py": '''"""Pagination helpers for order listings."""

PAGE_SIZE = 20


def get_page(results, page):
    """Return one page of results. Pages are 1-indexed."""
    if page < 1:
        raise ValueError("page must be >= 1")
    start = (page - 1) * PAGE_SIZE
    end = min(start + PAGE_SIZE, len(results))
    page_items = results[start:end]
    last_id = results[end - 1].id if page_items else None
    return {"items": page_items, "last_id": last_id}
''',
    "orders/views.py": '''"""HTTP handlers for the orders service."""
from orders.checkout import calculate_total
from orders.pagination import get_page


def post(request, cart_repo):
    cart = cart_repo.get_active_cart(request.user_id)
    total = calculate_total(cart)
    return {"status": 200, "total": str(total)}


def list_orders(request, order_repo):
    results = order_repo.all_for_user(request.user_id)
    return get_page(results, request.page)
''',
    "payments/__init__.py": "",
    "payments/gateway.py": '''"""Payment gateway client."""
from common.config import get_setting


def charge(amount, user_id, client):
    """Charge a user. Returns a normalized charge record."""
    response = client.post(
        "/v1/charges",
        json={"amount": amount, "user_id": user_id},
        timeout=get_setting("PAYMENT_TIMEOUT_SECONDS"),
    )
    return {
        "transaction_id": response["transaction_id"],
        "status": response["status"],
        "amount": response["amount"],
        "fee": response["fee"],
    }
''',
    "payments/refunds.py": '''"""Refund processing."""
from decimal import Decimal


def calculate_refund(original_amount, fee):
    """Amounts arrive from the gateway as strings, so coerce before arithmetic."""
    return Decimal(original_amount) - Decimal(fee)


def process(charge_record, gateway):
    refund_amount = calculate_refund(charge_record["amount"], charge_record["fee"])
    return gateway.refund(charge_record["transaction_id"], refund_amount)
''',
    "users/__init__.py": "",
    "users/session.py": '''"""Session lifetime checks."""
from datetime import datetime, timedelta, timezone

SESSION_TTL = timedelta(hours=12)


def is_expired(session):
    """Sessions store created_at as a timezone-aware UTC datetime."""
    now = datetime.now(timezone.utc)
    return (now - session.created_at) > SESSION_TTL
''',
    "users/profile.py": '''"""User profile helpers."""


def display_name(user):
    if user.nickname:
        return user.nickname
    return f"{user.first_name} {user.last_name}".strip()
''',
    "common/__init__.py": "",
    "common/config.py": '''"""Shared configuration."""
import os

DEFAULTS = {
    "PAYMENT_TIMEOUT_SECONDS": 30,
    "DB_TIMEOUT_SECONDS": 30,
    "CACHE_TTL_SECONDS": 300,
}


def get_setting(name):
    if name in DEFAULTS:
        return DEFAULTS[name]
    return os.environ[name]


def payment_api_key():
    return os.environ["PAYMENT_API_KEY"]
''',
    "common/cache.py": '''"""Tiny in-process cache shared across request threads."""
import threading

_lock = threading.Lock()
_store = {}


def set_many(entries):
    with _lock:
        _store.update(entries)


def evict_expired(now):
    """Drop entries whose expiry has passed.

    Runs on a background thread while requests still write to _store, so the
    lock is required.
    """
    with _lock:
        expired = [key for key, expires_at in _store.items() if expires_at < now]
        for key in expired:
            del _store[key]
''',
}


# ---------------------------------------------------------------------------
# Commits. Each entry is either a decoy (harmless) or a bug (ground truth).
#
# `edits` maps a file path to a (find, replace) pair applied to the current
# content of that file. `find` must match exactly once.
# ---------------------------------------------------------------------------

COMMITS: list[dict] = [
    # --- decoy ---
    {
        "kind": "decoy",
        "message": "orders: document the empty-cart contract",
        "edits": {
            "orders/checkout.py": (
                "def apply_discount(total, percent):",
                "def apply_discount(total, percent):\n    # percent is a whole number, e.g. 15 for 15% off",
            )
        },
    },
    # --- BUG 1: null dereference ---
    {
        "kind": "bug",
        "id": "null-deref-cart",
        "bug_class": "null-deref",
        "service": "orders",
        "message": "orders: simplify calculate_total",
        "edits": {
            "orders/checkout.py": (
                '    if cart is None:\n        return Decimal("0")\n    return sum',
                "    return sum",
            )
        },
        "stacktrace": """Traceback (most recent call last):
  File "/app/orders/views.py", line 8, in post
    total = calculate_total(cart)
  File "/app/orders/checkout.py", line 12, in calculate_total
    return sum(item.price * item.quantity for item in cart.items)
AttributeError: 'NoneType' object has no attribute 'items'""",
        "expected_keywords": ["cart", "none", "null", "guard"],
        "expected_fix": "Restore the `if cart is None` guard in calculate_total so an absent cart returns Decimal('0').",
    },
    # --- decoy touching the SAME file, landing after the bug ---
    {
        "kind": "decoy",
        "message": "orders: tidy imports in checkout",
        "edits": {
            "orders/checkout.py": (
                '"""Cart total calculation for the orders service."""',
                '"""Cart total calculation for the orders service."""\n# NOTE: totals are Decimal throughout; never float.',
            )
        },
    },
    # --- BUG 2: off-by-one ---
    {
        "kind": "bug",
        "id": "off-by-one-pagination",
        "bug_class": "off-by-one",
        "service": "orders",
        "message": "orders: return the boundary id for cursor paging",
        "edits": {
            "orders/pagination.py": (
                "    last_id = results[end - 1].id if page_items else None",
                "    last_id = results[end].id if page_items else None",
            )
        },
        "stacktrace": """Traceback (most recent call last):
  File "/app/orders/views.py", line 14, in list_orders
    return get_page(results, request.page)
  File "/app/orders/pagination.py", line 13, in get_page
    last_id = results[end].id if page_items else None
IndexError: list index out of range""",
        "expected_keywords": ["index", "off-by-one", "boundary", "last"],
        "expected_fix": "Use results[end - 1] — `end` is an exclusive slice bound, so indexing it walks off the list.",
    },
    # --- BUG 3: bad config value ---
    {
        "kind": "bug",
        "id": "bad-config-db-timeout",
        "bug_class": "bad-config",
        "service": "common",
        "message": "common: tune database timeout",
        "edits": {
            "common/config.py": (
                '    "DB_TIMEOUT_SECONDS": 30,',
                '    "DB_TIMEOUT_SECONDS": 0.001,',
            )
        },
        "stacktrace": """Traceback (most recent call last):
  File "/app/payments/gateway.py", line 9, in charge
    response = client.post(
  File "/app/common/config.py", line 14, in get_setting
    return DEFAULTS[name]
django.db.utils.OperationalError: could not connect to server: Connection timed out
	Is the server running on host "db" and accepting TCP/IP connections on port 5432?""",
        "expected_keywords": ["timeout", "config", "db_timeout", "value"],
        "expected_fix": "Restore DB_TIMEOUT_SECONDS to a realistic value (30s); 0.001s expires before any connection can complete.",
    },
    # --- decoy ---
    {
        "kind": "decoy",
        "message": "common: add cache ttl comment",
        "edits": {
            "common/config.py": (
                '    "CACHE_TTL_SECONDS": 300,',
                '    "CACHE_TTL_SECONDS": 300,  # 5 minutes',
            )
        },
    },
    # --- BUG 4: broken API contract ---
    {
        "kind": "bug",
        "id": "broken-contract-txn-id",
        "bug_class": "broken-api-contract",
        "service": "payments",
        "message": "payments: align charge record with gateway v2 field names",
        "edits": {
            "payments/gateway.py": (
                '        "transaction_id": response["transaction_id"],',
                '        "txn_id": response["transaction_id"],',
            )
        },
        "stacktrace": """Traceback (most recent call last):
  File "/app/payments/refunds.py", line 12, in process
    return gateway.refund(charge_record["transaction_id"], refund_amount)
KeyError: 'transaction_id'""",
        "expected_keywords": ["transaction_id", "txn_id", "contract", "rename", "key"],
        "expected_fix": "gateway.charge now emits 'txn_id' but refunds.process still reads 'transaction_id'. Align the two.",
    },
    # --- BUG 5: race condition ---
    {
        "kind": "bug",
        "id": "race-cache-evict",
        "bug_class": "race-condition",
        "service": "common",
        "message": "common: reduce lock contention in cache eviction",
        "edits": {
            "common/cache.py": (
                "    with _lock:\n        expired = [key for key, expires_at in _store.items() if expires_at < now]\n        for key in expired:\n            del _store[key]",
                "    expired = [key for key, expires_at in _store.items() if expires_at < now]\n    for key in expired:\n        del _store[key]",
            )
        },
        "stacktrace": """Traceback (most recent call last):
  File "/app/common/cache.py", line 19, in evict_expired
    expired = [key for key, expires_at in _store.items() if expires_at < now]
RuntimeError: dictionary changed size during iteration""",
        "expected_keywords": ["lock", "race", "concurrent", "thread", "iteration"],
        "expected_fix": "Restore the `with _lock:` block around eviction; _store is mutated by request threads during iteration.",
    },
    # --- decoy touching the same file as bug 5 ---
    {
        "kind": "decoy",
        "message": "common: clarify cache docstring",
        "edits": {
            "common/cache.py": (
                '"""Tiny in-process cache shared across request threads."""',
                '"""Tiny in-process cache shared across request threads.\n\nNot a replacement for Redis; process-local only.\n"""',
            )
        },
    },
    # --- BUG 6: wrong env var name ---
    {
        "kind": "bug",
        "id": "wrong-env-var-payment-key",
        "bug_class": "wrong-env-var",
        "service": "common",
        "message": "common: standardise payment env var naming",
        "edits": {
            "common/config.py": (
                '    return os.environ["PAYMENT_API_KEY"]',
                '    return os.environ["PAYMENTS_API_KEY"]',
            )
        },
        "stacktrace": """Traceback (most recent call last):
  File "/app/payments/gateway.py", line 7, in charge
    api_key = payment_api_key()
  File "/app/common/config.py", line 21, in payment_api_key
    return os.environ["PAYMENTS_API_KEY"]
  File "/usr/local/lib/python3.12/os.py", line 679, in __getitem__
    raise KeyError(key) from None
KeyError: 'PAYMENTS_API_KEY'""",
        "expected_keywords": ["env", "environment", "payment_api_key", "payments_api_key", "name"],
        "expected_fix": "The deployed environment defines PAYMENT_API_KEY; revert the rename or update the environment.",
    },
    # --- BUG 7: type coercion removed ---
    {
        "kind": "bug",
        "id": "type-coercion-refund",
        "bug_class": "type-error",
        "service": "payments",
        "message": "payments: drop redundant Decimal casts in refund maths",
        "edits": {
            "payments/refunds.py": (
                "    return Decimal(original_amount) - Decimal(fee)",
                "    return original_amount - fee",
            )
        },
        "stacktrace": """Traceback (most recent call last):
  File "/app/payments/refunds.py", line 11, in process
    refund_amount = calculate_refund(charge_record["amount"], charge_record["fee"])
  File "/app/payments/refunds.py", line 7, in calculate_refund
    return original_amount - fee
TypeError: unsupported operand type(s) for -: 'str' and 'str'""",
        "expected_keywords": ["decimal", "string", "str", "cast", "coercion", "type"],
        "expected_fix": "Restore the Decimal() casts — the gateway delivers amount and fee as strings.",
    },
    # --- BUG 8: timezone-naive datetime ---
    {
        "kind": "bug",
        "id": "timezone-naive-session",
        "bug_class": "timezone",
        "service": "users",
        "message": "users: use local clock for session expiry",
        "edits": {
            "users/session.py": (
                "    now = datetime.now(timezone.utc)",
                "    now = datetime.now()",
            )
        },
        "stacktrace": """Traceback (most recent call last):
  File "/app/users/session.py", line 11, in is_expired
    return (now - session.created_at) > SESSION_TTL
TypeError: can't subtract offset-naive and offset-aware datetimes""",
        "expected_keywords": ["timezone", "naive", "aware", "utc", "datetime"],
        "expected_fix": "Restore datetime.now(timezone.utc); created_at is timezone-aware so `now` must be too.",
    },
    # --- final decoys, so the newest commits are innocent ---
    {
        "kind": "decoy",
        "message": "users: handle blank nickname in display_name",
        "edits": {
            "users/profile.py": (
                "    if user.nickname:",
                "    if user.nickname and user.nickname.strip():",
            )
        },
    },
    {
        "kind": "decoy",
        "message": "docs: list services in README",
        "edits": {
            "README.md": (
                "- `common`   - shared config and cache",
                "- `common`   - shared config and cache\n\nRun tests with `pytest`.",
            )
        },
    },
]
