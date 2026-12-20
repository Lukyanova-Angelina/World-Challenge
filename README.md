# Агент для World Challenge

## Коротко

Автономный LLM-агент для многошаговых вопросов из World Challenge. Получает вопрос на английском + инструменты, сам решает что вызвать и в каком порядке, возвращает короткий ответ.

Модель — `openai/gpt-6-luna` через свой OpenAI-совместимый прокси. Фреймворк — LangChain 1.5, `create_agent`.

Лучший результат: 93/100, avg 4.89 calls.

## Что я сделала

Основа — `create_agent` из baseline. Свой ReAct-цикл писать не стала: работает и так, а обёртки поверх дают нужную гибкость. Что добавила:

**Промпт.** К базовому системному промпту дописала 6 строк на английском — про формат ответа и поведение при ошибках инструментов. Это дало основной эффект: в baseline модель отвечала «5 letters» вместо «5» или «2?» вместо «2», а с промптом отвечает чисто. Например:

- «Return only the final answer — no explanation, no extra words...»
- «If a tool returns an error or 'No data found', do not retry the same tool...»
- «Do not substitute real-world facts for missing dataset data...»

**normalize.py.** Финальный ответ нормализую под формат вопроса. `detect_format` по тексту вопроса определяет что просят (число / слово / бинарная строка / буква), а `normalize_answer` применяет преобразование. Логика консервативная: если непонятно — возвращаю как есть. Лучше пропустить нормализацию, чем испортить правильный ответ.

Тут была ошибка. Сначала для `char` я брала первую букву откуда угодно — и это резало составные ответы вроде «os» (вопрос «give the two lowercase letters together») до «o». Потеряла из-за этого задачу на валидации. Переделала: трогаю только если ответ ровно 1 буква.

**tracer.py.** По `TRACE=1` пишет полный трейс каждой задачи в `runs/run-<id>/task-NNN.json`: вопрос, инструменты, все шаги (LLM-вызовы с tool_calls, tool-вызовы с результатами), финальный ответ, счётчики. Без этого не видела, что внутри, и не могла разобрать провалы. Сделан как `AgentMiddleware` из langchain 1.5 — родной механизм, не надо переписывать вызовы в submit.py.

**run_limit.** `ModelCallLimitMiddleware(run_limit=13)` вместо 10. Серверный лимит на инструменты (10) всё равно действует, но модель успевает дать финальный ответ (в baseline один раз упёрлась в 10 model-вызовов и вернула None).

## Что не сработало / не стала делать

- Более агрессивная нормализация — стало хуже, обрезала правильные ответы. Вернула к минимальной.
- Длинные промпты — эффект хуже, чем от 6 ключевых строк.
- `reasoning_effort="none"` — проверила, tool calling работает и без этого. А рассуждения на многошаговых цепочках полезны.
- Свой ReAct-цикл — не нужно, create_agent работает.
- `submit.py` не трогала, всё через обёртки.

## Ошибки, которые остались

В финальном прогоне 7 провалов:

- 4 data-gap (в датасете просто нет данных для ответа — агент возвращает «Unknown»);
- 2 wrong_transform (семантика инструмента `date_digit_sum` / `distinct_combinations` — не наша зона);
- 1 expired (машина перезагрузилась в середине прогона, задача не переигралась).

Промптом это не чинится. Дальше улучшать нужно либо датасет, либо инструменты.

## Файлы

- `agent.py` — агент (обёртки _NormalizeAgent/TracedAgent + промпт + run_limit 13)
- `normalize.py` — нормализация финального ответа
- `tracer.py` — трейсер (опциональный, TRACE=1)
- `test_normalize.py`, `test_tracer.py` — юнит-тесты
- `AI_AGENTS.md` — что делала по шагам
- `AI_PROMPTS.md` — промты, которые давала кодовому агенту Cline

Baseline-файлы (`submit.py`, `pyproject.toml`, `uv.lock`, `.env.example`, `.gitignore`) в ветку не входят — они берутся из baseline при клонировании (см. «Как запустить»).

## Как запустить

Эта ветка — патч поверх baseline-решения. Baseline доступен по адресу:
https://github.com/spbuiinod2026/ChallengeBaseline

1. Клонируйте baseline:
   git clone https://github.com/spbuiinod2026/ChallengeBaseline.git
   cd ChallengeBaseline

2. Скопируйте файлы из этой ветки в корень baseline (поверх):
   agent.py, normalize.py, tracer.py, test_normalize.py, test_tracer.py

3. Установите зависимости:
   uv sync

4. Создайте .env (на основе .env.example из baseline) и заполните:
   CHALLENGE_URL=https://2.27.2.47:8444
   CHALLENGE_KEY=<ключ от преподавателя>
   LLM_BASE_URL=<ваш OpenAI-совместимый прокси, с /v1 на конце>
   LLM_MODEL=openai/gpt-6-luna
   LLM_API_KEY=<ключ прокси>

5. Добавьте в .gitignore строку `runs/` (трейсер пишет туда при TRACE=1).

6. Пробный прогон:
   printf 'ФИО\nГруппа\n' | uv run submit.py --new --limit 3

7. Полный прогон в фоне:
   printf 'ФИО\nГруппа\n' | nohup env TRACE=1 uv run submit.py --new > /tmp/run.log 2>&1 &

При обрыве (обычно RemoteProtocolError) — продолжить без --new: `uv run submit.py`.

Зависимости: langchain, langchain-openai, langgraph, httpx, python-dotenv. Полный список — в pyproject.toml baseline.

## Про AI-агентов

Задание разрешает использовать кодовых агентов при разработке. Я использовала Cline — он писал код, я направляла. Промты, которые ему давала, лежат в AI_PROMPTS.md. Архитектуру и решения понимаю, могу объяснить каждое.
