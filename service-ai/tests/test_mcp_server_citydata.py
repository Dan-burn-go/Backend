"""get_place_status 응답 요약 로직 테스트 (외부 호출 없음)."""

from datetime import date

from app.ai.mcp.server import _summarize

TODAY = date(2026, 5, 5)


def _citydata(**overrides):
    base = {
        "AREA_NM": "강남역",
        "ACDNT_CNTRL_STTS": [],
        "EVENT_STTS": [],
        "ROAD_TRAFFIC_STTS": {"AVG_ROAD_DATA": {"ROAD_TRAFFIC_IDX": "서행", "ROAD_TRAFFIC_SPD": 18}},
        "WEATHER_STTS": [{"TEMP": "7.5", "PRECPT_TYPE": "없음", "PCP_MSG": "비 소식 없음"}],
        "LIVE_DST_MESSAGE": [],
    }
    base.update(overrides)
    return base


def _event(name, period, place="강남역 광장"):
    return {"EVENT_NM": name, "EVENT_PERIOD": period, "EVENT_PLACE": place, "THUMBNAIL": "x"}


def test_keeps_only_today_offline_events():
    data = _citydata(EVENT_STTS=[
        _event("오늘 콘서트", "2026-05-05~2026-05-05"),
        _event("지난 행사", "2026-04-01~2026-04-30"),
        _event("다음 행사", "2026-05-06~2026-05-07"),
        _event("온라인 모집", "2026-01-01~2026-12-31", place="온라인 접수"),
        _event("기간 이상", "미정"),
    ])
    out = _summarize(data, TODAY)
    assert out["events"] == [{"name": "오늘 콘서트", "period": "2026-05-05~2026-05-05", "place": "강남역 광장"}]


def test_passes_accidents_and_disaster_messages_through():
    acc = {"ACDNT_TYPE": "집회및행사", "ACDNT_INFO": "테헤란로 2차로 통제"}
    msg = {"MSG_CN": "집회로 교통 혼잡 예상"}
    out = _summarize(_citydata(ACDNT_CNTRL_STTS=[acc], LIVE_DST_MESSAGE=[msg]), TODAY)
    assert out["accidents"] == [acc]
    assert out["disaster_messages"] == [msg]


def test_road_and_weather_summary():
    out = _summarize(_citydata(), TODAY)
    assert out["road"] == {"status": "서행", "speed_kmh": 18}
    assert out["weather"] == {"temp": "7.5", "precipitation": "없음", "message": "비 소식 없음"}


def test_missing_sections_are_empty():
    out = _summarize({"AREA_NM": "강남역"}, TODAY)
    assert out == {
        "area_name": "강남역",
        "accidents": [],
        "events": [],
        "road": None,
        "weather": None,
        "disaster_messages": [],
    }


def test_drops_long_running_exhibitions():
    data = _citydata(EVENT_STTS=[
        _event("주말 축제", "2026-05-03~2026-05-09"),
        _event("상설 전시", "2026-05-01~2026-05-31"),
    ])
    names = [e["name"] for e in _summarize(data, TODAY)["events"]]
    assert names == ["주말 축제"]
