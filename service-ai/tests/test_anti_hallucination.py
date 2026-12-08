"""도시데이터 원인 신호 판별 헬퍼 단위 테스트.

운영 사고: 모델이 근거 없이 "프로야구 경기로 인한 혼잡"처럼 사건을 지어낸 사례.
→ 도시데이터에 원인 신호가 없으면 tool 결과를 신뢰하지 않고 일반 분석으로 재생성.
"""

from __future__ import annotations

from app.ai.openai.client import _has_cause_signal

_EMPTY = {
    "accidents": [],
    "events": [],
    "road": {"status": "정체", "speed_kmh": 10},
    "weather": {"temp": "20", "precipitation": "없음", "message": ""},
    "disaster_messages": [],
}


def test_false_when_nothing_but_road():
    # 도로 정체는 혼잡의 결과일 수 있어 신호로 보지 않는다
    assert _has_cause_signal([_EMPTY]) is False


def test_false_on_error_or_empty():
    assert _has_cause_signal([]) is False
    assert _has_cause_signal([{"error": "citydata_failed"}]) is False


def test_true_on_accident_event_or_disaster():
    assert _has_cause_signal([{**_EMPTY, "accidents": [{"ACDNT_INFO": "집회"}]}]) is True
    assert _has_cause_signal([{**_EMPTY, "events": [{"name": "축제"}]}]) is True
    assert _has_cause_signal([{**_EMPTY, "disaster_messages": [{"MSG_CN": "호우"}]}]) is True


def test_true_on_precipitation():
    rain = {**_EMPTY, "weather": {"precipitation": "비"}}
    assert _has_cause_signal([rain]) is True


def test_any_result_with_signal_is_enough():
    assert _has_cause_signal([_EMPTY, {**_EMPTY, "events": [{"name": "축제"}]}]) is True
