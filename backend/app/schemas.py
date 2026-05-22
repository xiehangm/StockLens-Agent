from __future__ import annotations

from typing import Any, Optional

from pydantic import BaseModel, Field


class StockQuoteRequest(BaseModel):
    symbol: str = Field(..., min_length=1, max_length=32)


class ChatStreamRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=4000)
    symbol: Optional[str] = Field(default=None, max_length=32)
    conversation_id: Optional[str] = None


class ApiResponse(BaseModel):
    ok: bool = True
    data: Any

