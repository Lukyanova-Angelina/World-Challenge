import os

from langchain.agents import create_agent
from langchain.agents.middleware import ModelCallLimitMiddleware
from langchain_core.messages import AIMessage

from normalize import normalize_answer

SYSTEM_PROMPT = (
    "Ответь на вопрос с помощью доступных инструментов. "
    "Используй результаты вызовов для выбора следующих действий. "
    "Верни один короткий ответ без пояснений в формате вопроса.\n"
    "Return only the final answer — no explanation, no extra words, no punctuation unless required by the format.\n"
    "If the question asks for a number, return only digits (and a leading minus if negative).\n"
    "If the question asks for a word or name, return only that word, without quotes or trailing punctuation.\n"
    "If the question asks for a binary string, return only 0s and 1s.\n"
    "If the question asks for an initial, return a single letter; lowercase if the question says 'lowercase'.\n"
    "If a tool returns an error or 'No data found', do not retry the same tool. "
    "Look at the available tools and try a different tool that could provide the same information.\n"
    "If a dedicated tool exists for the required extraction, counting, sum, or transformation, "
    "call it instead of computing mentally.\n"
    "Verify first vs last, distinct vs ordered, and letter vs word before answering.\n"
    "Do not repeat the same tool call with the same arguments; vary the tool or its parameters instead.\n"
    "Do not substitute real-world facts for missing dataset data: rely only on the tool results."
)


def _trace_enabled() -> bool:
    return os.getenv("TRACE", "").strip().lower() in {"1", "true", "yes", "on"}


def _extract_question(inputs) -> "str | None":
    """Достаёт текст первого human-сообщения из inputs (dict или BaseMessage)."""
    messages = inputs.get("messages") if isinstance(inputs, dict) else inputs
    for message in messages or []:
        if isinstance(message, dict):
            role = message.get("role") or message.get("type")
            content = message.get("content")
        else:
            role = getattr(message, "type", None)
            content = getattr(message, "content", None)
        if role in ("user", "human") and isinstance(content, str) and content:
            return content
    return None


def _last_answer_message(result):
    """Возвращает финальный AIMessage без tool_calls (как в submit.py), иначе None."""
    if not isinstance(result, dict):
        return None
    messages = result.get("messages") or []
    if not messages:
        return None
    last = messages[-1]
    if isinstance(last, AIMessage) and not getattr(last, "tool_calls", None):
        return last
    return None


class _NormalizeAgent:
    """Обёртка над агентом: нормализует финальный ответ (normalize.normalize_answer).

    Трейсер оборачивает её снаружи: сырой ответ передаётся трейсеру
    (``raw_final_answer``) до нормализации, а трейс пишется позже — поэтому
    ``final_answer`` в трейсе уже нормализованный. Без ``TRACE=1`` работает
    самостоятельно (``tracer is None``).
    """

    def __init__(self, agent, tracer=None) -> None:
        self._agent = agent
        self._tracer = tracer

    def invoke(self, inputs, config=None, **kwargs):
        result = self._agent.invoke(inputs, config, **kwargs)
        last = _last_answer_message(result)
        if last is None or not isinstance(last.content, str):
            return result
        raw = last.content
        question = _extract_question(inputs)
        if question is None:
            return result
        if self._tracer is not None:
            self._tracer.note_raw_answer(raw)
        normalized = normalize_answer(raw, question)
        if normalized != raw:
            if hasattr(last, "model_copy"):
                result["messages"][-1] = last.model_copy(update={"content": normalized})
            else:
                result["messages"][-1] = AIMessage(
                    content=normalized,
                    id=getattr(last, "id", None),
                    additional_kwargs=getattr(last, "additional_kwargs", None) or {},
                    response_metadata=getattr(last, "response_metadata", None) or {},
                )
        return result

    def __getattr__(self, item):
        return getattr(self._agent, item)


def build_agent(model, tools):
    middleware = [ModelCallLimitMiddleware(run_limit=13, exit_behavior="end")]
    tracer = None
    if _trace_enabled():
        # Опциональный трейсер: импортируется только при TRACE=1,
        # чтобы выключенный трейс не влиял на поведение агента.
        from tracer import Tracer, TracingMiddleware

        tracer = Tracer(tools)
        middleware.append(TracingMiddleware(tracer))
    agent = create_agent(
        model=model,
        tools=tools,
        system_prompt=SYSTEM_PROMPT,
        middleware=middleware,
    )
    if tracer is not None:
        # Трейсер снаружи: финализирует и пишет трейс после нормализации,
        # поэтому final_answer в трейсе нормализованный, а raw_final_answer — сырой.
        return tracer.wrap(_NormalizeAgent(agent, tracer=tracer))
    return _NormalizeAgent(agent)
