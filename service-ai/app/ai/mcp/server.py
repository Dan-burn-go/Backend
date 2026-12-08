"""In-process MCP 서버 — get_place_status tool 제공.

- 같은 프로세스 안에서 in-memory transport로 클라이언트 연결
- 서울시 실시간 도시데이터(citydata) API 로 장소별 사고통제·행사·도로·날씨·재난문자 조회
- 인터넷 검색 대신 공식 데이터만 써서 원인 분석 결과를 일관되게 유지
"""

from __future__ import annotations

import logging
from datetime import date, datetime
from typing import Any
from urllib.parse import quote
from zoneinfo import ZoneInfo

import httpx
from mcp.server.fastmcp import FastMCP

from app.config import settings

logger = logging.getLogger(__name__)
# httpx INFO 로그는 요청 URL(서울시 API 키 포함)을 남기므로 끔
logging.getLogger("httpx").setLevel(logging.WARNING)

mcp_server = FastMCP("ai-citydata-server")

_KST = ZoneInfo("Asia/Seoul")
CITYDATA_URL = "http://openapi.seoul.go.kr:8088/{key}/json/citydata/1/5/{area}"
MAX_ITEMS = 5
# 이보다 긴 행사(상설 전시 등)는 갑작스러운 혼잡의 원인이 아니라고 본다
MAX_EVENT_DAYS = 7


@mcp_server.tool()
async def get_place_status(area_name: str) -> dict[str, Any]:
    """서울시 실시간 도시데이터로 장소의 혼잡 원인 후보를 조회.

    Args:
        area_name: 혼잡 이벤트의 area_name 그대로 (예: "강남역")

    Returns:
        성공: {"area_name", "accidents", "events", "road", "weather", "disaster_messages"}
        실패: {"error": "citydata_timeout" | "citydata_failed"}

    accidents 는 사고·공사·집회 등 도로 통제, events 는 오늘 현장에서 열리는 7일 미만 행사만 담는다.
    실패해도 분석은 계속 진행되도록 에러 dict 를 반환한다 (WARN).
    """
    url = CITYDATA_URL.format(key=settings.seoul_api_key, area=quote(area_name))
    try:
        async with httpx.AsyncClient(timeout=settings.mcp_tool_timeout_seconds) as client:
            response = await client.get(url)
            response.raise_for_status()
            data = response.json()["CITYDATA"]
    except httpx.TimeoutException:
        logger.warning("[MCP] get_place_status 타임아웃 - area=%s", area_name)
        return {"error": "citydata_timeout"}
    except Exception as e:
        logger.warning("[MCP] get_place_status 실패 - area=%s, error=%s", area_name, type(e).__name__)
        return {"error": "citydata_failed"}
    return _summarize(data, datetime.now(_KST).date())


def _summarize(data: dict[str, Any], today: date) -> dict[str, Any]:
    """citydata 응답에서 원인 판단에 필요한 항목만 추린다."""
    road = (data.get("ROAD_TRAFFIC_STTS") or {}).get("AVG_ROAD_DATA")
    weather = (data.get("WEATHER_STTS") or [None])[0]
    return {
        "area_name": data.get("AREA_NM", ""),
        "accidents": (data.get("ACDNT_CNTRL_STTS") or [])[:MAX_ITEMS],
        "events": [
            {"name": e.get("EVENT_NM"), "period": e.get("EVENT_PERIOD"), "place": e.get("EVENT_PLACE")}
            for e in data.get("EVENT_STTS") or []
            if _is_today_offline(e, today)
        ][:MAX_ITEMS],
        "road": road and {"status": road.get("ROAD_TRAFFIC_IDX"), "speed_kmh": road.get("ROAD_TRAFFIC_SPD")},
        "weather": weather and {
            "temp": weather.get("TEMP"),
            "precipitation": weather.get("PRECPT_TYPE"),
            "message": weather.get("PCP_MSG"),
        },
        "disaster_messages": (data.get("LIVE_DST_MESSAGE") or [])[:MAX_ITEMS],
    }


def _is_today_offline(event: dict[str, Any], today: date) -> bool:
    """오늘 열리는 짧은 현장 행사면 True (온라인, 장기 전시 제외)."""
    if "온라인" in (event.get("EVENT_PLACE") or ""):
        return False
    try:
        start, end = (date.fromisoformat(s.strip()) for s in event["EVENT_PERIOD"].split("~"))
    except (KeyError, ValueError, AttributeError):
        return False
    return start <= today <= end and (end - start).days < MAX_EVENT_DAYS
