from typing import Annotated

from fastapi import Header


IdempotencyKeyDep = Annotated[
    str | None,
    Header(alias="Idempotency-Key"),
]
