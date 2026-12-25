"""Tool groups. Importing ``app.tools.registry`` does not auto-register; ``app.tools.load_all`` does."""


def load_all() -> None:
    from app.tools import booking_tools, read_tools, refund_tools  # noqa: F401  (side-effect registration)
