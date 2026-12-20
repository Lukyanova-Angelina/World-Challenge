"""Трейсер задач для агента челленджа (наблюдаемость, Шаг 3).

Модуль опционален: подключается из ``agent.py`` только при ``TRACE=1``, поэтому
при выключенном трейсе агент работает ровно как baseline.

Собирает полный транскрипт одной задачи:
  * шаги модели (текст, tool_calls, reasoning),
  * вызовы инструментов (имя, аргументы, результат),
  * финальный ответ (после нормализации), сырой ответ модели (``raw_final_answer``)
    и флаг ``normalized``, а также причину, если ответ не извлечён,
и атомарно пишет его в ``runs/run-<run_id>/task-<NNN>.json``.

Примечание: при ``final_reason == "tool_call_limit"`` значение ``n_llm_calls``
занижено на 1 — инжект AIMessage от ModelCallLimitMiddleware идёт через
``before_model``, а не через ``wrap_model_call``, поэтому этот вызов модели не
учитывается в счётчике.
"""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
import traceback
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from langchain.agents.middleware import AgentMiddleware
from langchain_core.messages import AIMessage

# Префикс искусственного сообщения ModelCallLimitMiddleware
# (см. langchain/agents/middleware/model_call_limit.py).
LIMIT_MESSAGE_PREFIX = "Model call limits exceeded:"

DEFAULT_TRACE_DIR = "runs"
DEFAULT_RUN_ID = "norun"

# Ограничения, чтобы не раздувать трейсы.
MAX_RESULT_CHARS = 20000
MAX_CONTENT_CHARS = 20000
MAX_REASONING_CHARS = 1000


def _now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat()


def _sha1(text: str) -> str:
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:16]


def _message_text(message: Any) -> str:
    text = getattr(message, "text", None)
    if text:
        return text if isinstance(text, str) else str(text)
    content = getattr(message, "content", None)
    if isinstance(content, str):
        return content
    if content is None:
        return ""
    return str(content)


def _clip(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    return text[:limit] + f"...<truncated {len(text) - limit} chars>"


def _maybe_clip(value: Any, limit: int) -> Any:
    """Возвращает ``value`` как есть, если он короткий; иначе — строку-обрезку."""
    try:
        serialized = json.dumps(value, ensure_ascii=False, default=str)
    except (TypeError, ValueError):
        serialized = str(value)
    if len(serialized) <= limit:
        return value
    return serialized[:limit] + f"...<truncated {len(serialized) - limit} chars>"


def _read_run_id() -> str:
    try:
        data = json.loads(Path(".run.json").read_text(encoding="utf-8"))
        return str(data.get("id") or DEFAULT_RUN_ID)
    except (FileNotFoundError, ValueError):
        return DEFAULT_RUN_ID


def _atomic_write_json(path: Path, payload: Any) -> None:
    """Пишет JSON атомарно: во временный файл рядом, затем os.replace."""
    path.parent.mkdir(parents=True, exist_ok=True)
    data = json.dumps(payload, ensure_ascii=False, indent=2, default=str)
    fd, tmp_name = tempfile.mkstemp(dir=str(path.parent), prefix=".tmp-", suffix=".json")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_name, path)
    except BaseException:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


class Tracer:
    """Состояние трейса одной задачи (создаётся заново на каждую задачу)."""

    def __init__(self, tools: Any, trace_dir: str | os.PathLike | None = None,
                 run_id: str | None = None) -> None:
        self.trace_dir = Path(trace_dir or os.getenv("TRACE_DIR", DEFAULT_TRACE_DIR))
        self.run_id = run_id or _read_run_id()
        self.tools_available = [str(getattr(tool, "name", tool)) for tool in (tools or [])]
        self.steps: list[dict[str, Any]] = []
        self.n_llm_calls = 0
        self.n_tool_calls = 0
        self.question: str | None = None
        self.question_sha1: str | None = None
        self.started_at = _now()
        self.finished_at: str | None = None
        self.final_answer: str | None = None
        self.raw_final_answer: str | None = None
        self.normalized = False
        self.final_reason: str | None = None
        self.error: str | None = None
        self.seq: int | None = None
        self._finalized = False
        self._written = False

    # --- фиксация вопроса -------------------------------------------------
    def record_question(self, question: str | None) -> None:
        if self.question is not None or not question:
            return
        self.question = question
        self.question_sha1 = _sha1(question)

    def record_question_from_messages(self, messages: Any) -> None:
        if self.question is not None:
            return
        for message in messages or []:
            if getattr(message, "type", None) == "human":
                text = _message_text(message)
                if text:
                    self.record_question(text)
                return

    # --- фиксация шагов ---------------------------------------------------
    def add_llm_step(self, response_messages: Any) -> None:
        self.n_llm_calls += 1
        messages = response_messages or []
        if not isinstance(messages, (list, tuple)):
            messages = [messages]
        for message in messages:
            tool_calls = [
                {"name": call.get("name"), "args": call.get("args")}
                for call in (getattr(message, "tool_calls", None) or [])
                if isinstance(call, dict)
            ]
            reasoning = None
            extra = getattr(message, "additional_kwargs", None)
            if isinstance(extra, dict):
                reasoning = extra.get("reasoning_content")
            if not reasoning:
                meta = getattr(message, "response_metadata", None)
                if isinstance(meta, dict):
                    reasoning = meta.get("reasoning_content")
            self.steps.append({
                "type": "llm",
                "index": self.n_llm_calls,
                "content": _clip(_message_text(message), MAX_CONTENT_CHARS),
                "tool_calls": tool_calls,
                "reasoning": _clip(str(reasoning), MAX_REASONING_CHARS) if reasoning else None,
            })

    def add_tool_step(self, name: Any, args: Any, result: Any) -> None:
        self.n_tool_calls += 1
        self.steps.append({
            "type": "tool",
            "index": self.n_tool_calls,
            "name": name,
            "args": args,
            "result": _maybe_clip(result, MAX_RESULT_CHARS),
        })


    # --- финализация и запись --------------------------------------------
    def note_raw_answer(self, raw: str) -> None:
        """Запоминает сырой финальный ответ модели (до нормализации). Вызывает _NormalizeAgent."""
        self.raw_final_answer = raw

    def _record_no_answer(self, reason: str) -> None:
        """Фиксирует отсутствие ответа: final_answer/raw_final_answer пусты, normalized=False."""
        self.final_answer = None
        self.raw_final_answer = None
        self.normalized = False
        self.final_reason = reason

    def finalize(self, result: Any) -> None:
        """Идемпотентно вычисляет final_answer/raw_final_answer/normalized/final_reason. Повторный вызов — no-op."""
        if self._finalized:
            return
        self._finalized = True
        self.finished_at = _now()
        if self.error is not None:
            self._record_no_answer("error")
            return
        messages = (result.get("messages") or []) if isinstance(result, dict) else []
        last = messages[-1] if messages else None
        if not isinstance(last, AIMessage):
            self._record_no_answer("no_answer")
            return
        text = _message_text(last).strip()
        if text.startswith(LIMIT_MESSAGE_PREFIX):
            self._record_no_answer("tool_call_limit")
        elif getattr(last, "tool_calls", None):
            self._record_no_answer("tool_calls")
        elif text:
            self.final_answer = text
            self.final_reason = None
            if self.raw_final_answer is None:
                self.raw_final_answer = text
            self.normalized = self.raw_final_answer != self.final_answer
        else:
            self._record_no_answer("no_answer")

    def _next_seq(self, run_dir: Path) -> int:
        counter_file = run_dir / ".counter"
        try:
            current = int(counter_file.read_text(encoding="utf-8").strip())
        except (FileNotFoundError, ValueError):
            current = 0
        current += 1
        counter_file.write_text(str(current), encoding="utf-8")
        return current

    def _payload(self, filename: str) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "seq": self.seq,
            "task_file": filename,
            "question_sha1": self.question_sha1,
            "question": self.question,
            "tools_available": self.tools_available,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "n_llm_calls": self.n_llm_calls,
            "n_tool_calls": self.n_tool_calls,
            "steps": self.steps,
            "final_answer": self.final_answer,
            "raw_final_answer": self.raw_final_answer,
            "normalized": self.normalized,
            "final_reason": self.final_reason,
            "error": self.error,
        }

    def _append_index(self, path: Path, filename: str) -> None:
        record = {
            "seq": self.seq,
            "task_file": filename,
            "question_sha1": self.question_sha1,
            "question": self.question,
            "finished_at": self.finished_at,
            "n_tool_calls": self.n_tool_calls,
            "final_answer": self.final_answer,
            "raw_final_answer": self.raw_final_answer,
            "normalized": self.normalized,
            "final_reason": self.final_reason,
            "error": bool(self.error),
        }
        with path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")

    def write(self) -> None:
        """Идемпотентно пишет трейс. Повторный вызов — no-op (файл не перезаписывается)."""
        if self._written:
            return
        self._written = True
        if not self._finalized:
            self.finalize(None)
        run_dir = self.trace_dir / f"run-{self.run_id}"
        run_dir.mkdir(parents=True, exist_ok=True)
        self.seq = self._next_seq(run_dir)
        filename = f"task-{self.seq:03d}.json"
        _atomic_write_json(run_dir / filename, self._payload(filename))
        self._append_index(run_dir / "index.jsonl", filename)

    def wrap(self, agent: Any) -> "TracedAgent":
        return TracedAgent(agent, self)


class TracingMiddleware(AgentMiddleware):
    """Middleware: перехватывает вызовы модели и инструментов, наполняя трейсер."""

    def __init__(self, tracer: Tracer) -> None:
        super().__init__()
        self.tracer = tracer

    def before_agent(self, state: Any, runtime: Any) -> None:
        self.tracer.record_question_from_messages((state or {}).get("messages"))
        return None

    def wrap_model_call(self, request: Any, handler: Any) -> Any:
        self.tracer.record_question_from_messages(getattr(request, "messages", None))
        response = handler(request)
        messages = getattr(response, "result", None)
        if messages is None:
            messages = [response]
        self.tracer.add_llm_step(messages)
        return response

    def wrap_tool_call(self, request: Any, handler: Any) -> Any:
        tool_call = getattr(request, "tool_call", None) or {}
        name = tool_call.get("name")
        args = tool_call.get("args")
        try:
            result = handler(request)
        except BaseException as exc:
            self.tracer.add_tool_step(name, args, {"error": repr(exc)})
            raise
        content = getattr(result, "content", None)
        if content is None:
            content = str(result)
        self.tracer.add_tool_step(name, args, content)
        return result


class TracedAgent:
    """Прозрачная обёртка над скомпилированным агентом: логирует и пишет трейс.

    Покрывает ``invoke`` (единственный метод, который использует ``submit.py``);
    остальные методы/атрибуты проксируются в исходный агент через ``__getattr__``.
    """

    def __init__(self, agent: Any, tracer: Tracer) -> None:
        self._agent = agent
        self._tracer = tracer

    def invoke(self, inputs: Any, config: Any = None, **kwargs: Any) -> Any:
        try:
            result = self._agent.invoke(inputs, config, **kwargs)
        except BaseException:
            self._tracer.error = traceback.format_exc()
            self._tracer.finalize(None)
            self._tracer.write()
            raise
        self._tracer.finalize(result)
        self._tracer.write()
        return result

    def __getattr__(self, item: str) -> Any:
        return getattr(self._agent, item)

