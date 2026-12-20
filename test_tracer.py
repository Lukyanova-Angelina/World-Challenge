"""Юнит-тесты трейсера (без реального сервера и модели).

Запуск:  uv run python test_tracer.py

Все трейсы пишутся во временный каталог (переменная TRACE_DIR), поэтому реальный
``runs/`` не трогается. Проверяются кейсы:
  (a) нормальный ответ;
  (b) final_reason == "tool_calls";
  (c) final_reason == "tool_call_limit" (model_call_limit=1);
  (d) исключение -> error заполнен, final_answer == null, final_reason == "error";
  (e) TRACE выключен -> build_agent возвращает обёртку нормализации (baseline-путь);
  (f) нормализация через build_agent: сырой "2?" -> final_answer "2", normalized == true.
"""

from __future__ import annotations

import hashlib
import json
import os
import sys
import tempfile
from pathlib import Path

from langchain.agents import create_agent
from langchain.agents.middleware import ModelCallLimitMiddleware
from langchain_core.language_models.fake_chat_models import FakeMessagesListChatModel
from langchain_core.messages import AIMessage
from langchain_core.tools import tool

from tracer import LIMIT_MESSAGE_PREFIX, Tracer, TracingMiddleware


class FakeToolModel(FakeMessagesListChatModel):
    """FakeMessagesListChatModel с рабочим bind_tools (create_agent его вызывает)."""

    def bind_tools(self, tools, **kwargs):
        return self


@tool
def dummy_lookup(x: str) -> str:
    """Look up x and return a canned value."""
    return f"found:{x}"


@tool
def failing_lookup(x: str) -> str:
    """Always raise, to simulate a tool error."""
    raise RuntimeError("boom")


def _tool_call(name: str, value: str) -> AIMessage:
    return AIMessage(content="", tool_calls=[{"name": name, "args": {"x": value},
                                               "id": "c1", "type": "tool_call"}])


def _build(model, tools, tracer, run_limit: int = 10):
    middleware = [ModelCallLimitMiddleware(run_limit=run_limit, exit_behavior="end")]
    middleware.append(TracingMiddleware(tracer))
    agent = create_agent(model=model, tools=tools, system_prompt="test", middleware=middleware)
    return tracer.wrap(agent)


def _read(trace_dir, run_id: str, seq: int) -> dict:
    path = Path(trace_dir) / f"run-{run_id}" / f"task-{seq:03d}.json"
    return json.loads(path.read_text(encoding="utf-8"))


def case_normal(trace_dir):
    tracer = Tracer([dummy_lookup], trace_dir=trace_dir, run_id="t-normal")
    model = FakeToolModel(responses=[_tool_call("dummy_lookup", "a"), AIMessage(content="a")])
    agent = _build(model, [dummy_lookup], tracer)
    result = agent.invoke({"messages": [{"role": "user", "content": "fake question"}]},
                          config={"recursion_limit": 50})
    # прокси возвращает ровно то, что вернул агент: dict с messages
    assert isinstance(result, dict) and "messages" in result and len(result["messages"]) == 4
    trace = _read(trace_dir, "t-normal", 1)
    assert trace["final_answer"] == "a", trace
    assert trace["raw_final_answer"] == "a", trace
    assert trace["normalized"] is False, trace
    assert trace["final_reason"] is None
    assert trace["n_llm_calls"] == 2, trace["n_llm_calls"]
    assert trace["n_tool_calls"] == 1
    assert [s["type"] for s in trace["steps"]] == ["llm", "tool", "llm"]
    assert trace["tools_available"] == ["dummy_lookup"]
    assert trace["question"] == "fake question"
    assert trace["question_sha1"] == hashlib.sha1(b"fake question").hexdigest()[:16]
    assert trace["error"] is None
    return trace


def case_tool_calls(trace_dir):
    tracer = Tracer([dummy_lookup], trace_dir=trace_dir, run_id="t-toolcalls")
    tracer.record_question("q")
    tracer.add_llm_step([_tool_call("dummy_lookup", "a")])
    tracer.finalize({"messages": [_tool_call("dummy_lookup", "a")]})
    assert tracer.final_reason == "tool_calls" and tracer.final_answer is None
    assert tracer.raw_final_answer is None and tracer.normalized is False
    # идемпотентность finalize: повторный вызов не меняет результат
    tracer.finalize({"messages": [AIMessage(content="SHOULD-NOT-APPLY")]})
    assert tracer.final_reason == "tool_calls" and tracer.final_answer is None
    tracer.write()
    tracer.write()  # повторная запись — no-op
    files = list((Path(trace_dir) / "run-t-toolcalls").glob("task-*.json"))
    assert len(files) == 1, files
    return json.loads(files[0].read_text(encoding="utf-8"))


def case_tool_call_limit(trace_dir):
    tracer = Tracer([dummy_lookup], trace_dir=trace_dir, run_id="t-limit")
    model = FakeToolModel(responses=[_tool_call("dummy_lookup", "a"), AIMessage(content="unreachable")])
    agent = _build(model, [dummy_lookup], tracer, run_limit=1)
    agent.invoke({"messages": [{"role": "user", "content": "q"}]}, config={"recursion_limit": 50})
    trace = _read(trace_dir, "t-limit", 1)
    assert trace["final_reason"] == "tool_call_limit", trace
    assert trace["final_answer"] is None
    assert trace["raw_final_answer"] is None and trace["normalized"] is False, trace
    assert trace["n_llm_calls"] == 1, trace["n_llm_calls"]
    return trace


def case_error(trace_dir):
    tracer = Tracer([failing_lookup], trace_dir=trace_dir, run_id="t-error")
    agent = _build(FakeToolModel(responses=[_tool_call("failing_lookup", "a")]), [failing_lookup], tracer)
    raised = False
    try:
        agent.invoke({"messages": [{"role": "user", "content": "q"}]}, config={"recursion_limit": 50})
    except BaseException:
        raised = True
    assert raised, "ожидалось исключение из agent.invoke"
    trace = _read(trace_dir, "t-error", 1)
    assert trace["error"], trace
    assert trace["final_answer"] is None
    assert trace["final_reason"] == "error"
    assert trace["raw_final_answer"] is None and trace["normalized"] is False, trace
    return trace


def case_build_agent_trace(trace_dir):
    import agent as agent_module

    os.environ["TRACE"] = "1"
    os.environ["TRACE_DIR"] = str(trace_dir)
    try:
        model = FakeToolModel(responses=[_tool_call("dummy_lookup", "z"), AIMessage(content="z")])
        ag = agent_module.build_agent(model, [dummy_lookup])
        assert type(ag).__name__ == "TracedAgent", type(ag).__name__
        ag.invoke({"messages": [{"role": "user", "content": "wired question"}]},
                  config={"recursion_limit": 50})
    finally:
        os.environ.pop("TRACE", None)
        os.environ.pop("TRACE_DIR", None)
    found = [json.loads(p.read_text(encoding="utf-8")) for p in Path(trace_dir).glob("run-*/task-*.json")]
    assert any(
        t["question"] == "wired question" and t["final_answer"] == "z"
        and t["raw_final_answer"] == "z" and t["normalized"] is False
        for t in found
    ), found
    return {"wired": True, "final_answer": "z"}


def case_trace_disabled(trace_dir):
    import agent as agent_module

    os.environ.pop("TRACE", None)
    model = FakeToolModel(responses=[AIMessage(content="x")])
    ag = agent_module.build_agent(model, [dummy_lookup])
    assert type(ag).__name__ != "TracedAgent", type(ag).__name__
    assert type(ag).__name__ == "_NormalizeAgent", type(ag).__name__
    assert hasattr(ag, "invoke")
    return {"type": type(ag).__name__, "normalization_wrapper": True}


NORMALIZE_QUESTION = (
    "How many syllables are there in the last name of Dorian Keswick's paternal grandfather?"
)


def case_build_agent_normalize(trace_dir):
    """Сырой ответ модели "2?" -> нормализованный "2"; в трейсе raw/normalized/final."""
    import agent as agent_module

    sub = Path(trace_dir) / "normalize"
    os.environ["TRACE"] = "1"
    os.environ["TRACE_DIR"] = str(sub)
    try:
        model = FakeToolModel(responses=[AIMessage(content="2?")])
        ag = agent_module.build_agent(model, [dummy_lookup])
        assert type(ag).__name__ == "TracedAgent", type(ag).__name__
        result = ag.invoke({"messages": [{"role": "user", "content": NORMALIZE_QUESTION}]},
                           config={"recursion_limit": 50})
    finally:
        os.environ.pop("TRACE", None)
        os.environ.pop("TRACE_DIR", None)
    last = result["messages"][-1]
    assert isinstance(last, AIMessage) and last.content == "2", last.content
    traces = [json.loads(p.read_text(encoding="utf-8")) for p in Path(sub).glob("run-*/task-*.json")]
    trace = next(t for t in traces if t["question"] == NORMALIZE_QUESTION)
    assert trace["raw_final_answer"] == "2?", trace["raw_final_answer"]
    assert trace["final_answer"] == "2", trace["final_answer"]
    assert trace["normalized"] is True, trace["normalized"]
    return trace


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="tracer-test-") as trace_dir:
        cases = [
            ("normal", case_normal),
            ("tool_calls", case_tool_calls),
            ("tool_call_limit", case_tool_call_limit),
            ("error", case_error),
            ("build_agent_trace", case_build_agent_trace),
            ("build_agent_normalize", case_build_agent_normalize),
            ("trace_disabled", case_trace_disabled),
        ]
        failures = 0
        for name, fn in cases:
            try:
                info = fn(trace_dir)
                keys = ("final_answer", "raw_final_answer", "normalized",
                        "final_reason", "n_llm_calls", "n_tool_calls", "type")
                summary = {k: info.get(k) for k in keys if k in info}
                print(f"[PASS] {name}: {summary}")
            except Exception as exc:  # noqa: BLE001
                failures += 1
                print(f"[FAIL] {name}: {type(exc).__name__}: {exc}")
        print(f"\nLIMIT_MESSAGE_PREFIX = {LIMIT_MESSAGE_PREFIX!r}")
        print(f"traces written under temp dir: {trace_dir}")
        print("RESULT:", "ALL PASSED" if failures == 0 else f"{failures} FAILED")
        return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())

