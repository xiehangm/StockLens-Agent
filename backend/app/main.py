from __future__ import annotations

import asyncio
from typing import AsyncIterator

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse

from app.agents.aliyun import AliyunChatClient
from app.core.config import get_settings
from app.core.sse import sse_event
from app.market_data.alpha_vantage import AlphaVantageClient
from app.schemas import ApiResponse, ChatStreamRequest, StockQuoteRequest
from app.storage.repository import StorageRepository

settings = get_settings()
storage = StorageRepository(settings.database_url)
market_client = AlphaVantageClient(settings.alpha_vantage_api_key)
chat_client = AliyunChatClient(
    api_key=settings.aliyun_api_key,
    base_url=settings.aliyun_base_url,
    model=settings.aliyun_model,
)

app = FastAPI(title=settings.app_name)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
async def startup() -> None:
    storage.init_schema()


@app.get("/health")
async def health() -> dict[str, str]:
    return {
        "status": "ok",
        "app": settings.app_name,
        "llm_provider": settings.llm_provider,
        "market_provider": settings.market_provider,
    }


@app.get("/api/config")
async def public_config() -> dict[str, str]:
    return {
        "llm_provider": settings.llm_provider,
        "model": settings.aliyun_model,
        "market_provider": settings.market_provider,
    }


@app.post("/api/stocks/quote", response_model=ApiResponse)
async def stock_quote(request: StockQuoteRequest) -> ApiResponse:
    try:
        payload = await market_client.fetch_quote(request.symbol)
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    storage.save_market_snapshot(request.symbol, market_client.provider_name, payload)
    return ApiResponse(data=payload)


@app.get("/api/dashboard", response_model=ApiResponse)
async def dashboard() -> ApiResponse:
    return ApiResponse(data=storage.latest_dashboard())


@app.get("/api/conversations/{conversation_id}", response_model=ApiResponse)
async def conversation(conversation_id: str) -> ApiResponse:
    payload = storage.get_conversation(conversation_id)
    if payload is None:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return ApiResponse(data=payload)


@app.post("/api/chat/stream")
async def chat_stream(request: ChatStreamRequest) -> StreamingResponse:
    async def events() -> AsyncIterator[str]:
        conversation_id = request.conversation_id
        symbol = request.symbol.strip().upper() if request.symbol else None
        try:
            if not conversation_id:
                title = request.message.strip().replace("\n", " ")[:48] or "New analysis"
                conversation_id = storage.create_conversation(title=title, symbol=symbol)

            storage.save_message(conversation_id, "user", request.message)

            market_payload = None
            snapshot_id = None
            if symbol:
                market_payload = await market_client.fetch_quote(symbol)
                snapshot_id = storage.save_market_snapshot(
                    symbol,
                    market_client.provider_name,
                    market_payload,
                )

            yield sse_event(
                "meta",
                {
                    "conversation_id": conversation_id,
                    "symbol": symbol,
                    "snapshot_id": snapshot_id,
                    "model": settings.aliyun_model,
                },
            )

            messages = chat_client.build_messages(request.message, symbol, market_payload)
            chunks: list[str] = []
            async for token in chat_client.stream_chat(messages):
                chunks.append(token)
                yield sse_event("token", {"text": token})

            answer = "".join(chunks).strip()
            if not answer:
                answer = "模型没有返回内容，请稍后重试。"

            storage.save_message(conversation_id, "assistant", answer)
            report_id = storage.save_analysis_report(
                conversation_id=conversation_id,
                symbol=symbol,
                summary=answer[:500],
                payload={
                    "question": request.message,
                    "answer": answer,
                    "market_snapshot": market_payload,
                    "model": settings.aliyun_model,
                },
            )
            yield sse_event(
                "done",
                {
                    "conversation_id": conversation_id,
                    "report_id": report_id,
                },
            )
        except Exception as exc:
            yield sse_event("error", {"message": str(exc) or "流式分析失败"})
        finally:
            await asyncio.sleep(0)

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
