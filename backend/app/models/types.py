"""Custom SQLAlchemy column types."""

from decimal import Decimal

from sqlalchemy import String, TypeDecorator


class DecimalText(TypeDecorator):
    """Stores a Decimal as text so SQLite cannot round it.

    SQLite has no exact decimal type — SQLAlchemy's `Numeric` falls back to
    float there, which silently corrupts crypto amounts (0.1 + 0.2 problems on
    money). Persisting the canonical string keeps every digit intact and still
    sorts correctly for equality lookups.
    """

    impl = String(40)
    cache_ok = True

    def __init__(self, scale: int = 8, **kwargs):
        self.scale = scale
        super().__init__(**kwargs)

    def process_bind_param(self, value, dialect) -> str | None:
        if value is None:
            return None
        if not isinstance(value, Decimal):
            value = Decimal(str(value))
        # Normalise to a fixed number of places so "1.5" and "1.50000000"
        # are stored — and therefore compared — identically.
        return format(value.quantize(Decimal(1).scaleb(-self.scale)), "f")

    def process_result_value(self, value, dialect) -> Decimal | None:
        return None if value is None else Decimal(value)
