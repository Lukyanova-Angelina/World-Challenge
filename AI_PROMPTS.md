# История промтов для кодового агента Cline

**Проект:** автономный LLM-агент для World Challenge (многошаговые вопросы + инструменты)
**Автор решения:** Лукьянова Ангелина, 24.Б82-мм
**Инструмент разработки:** Cline (кодовый агент с доступом к файлам и командам)
**Период:** декабрь 2026

## О чём этот файл

Этот файл — приложение к сдаче, требуемое заданием: «Если при разработке использовались ИИ-агенты для программирования (Codex, Claude Code, Cursor и другие), приложите историю соответствующих сессий или набор использованных промптов».

Здесь собраны **все промты**, которые передавались кодовому агенту Cline при разработке решения. Промты приведены в хронологическом порядке, по этапам. Документ дополняет `AI_AGENTS.md` (там — краткое описание принятых решений) и `README_OURS.md` (архитектура и инструкция по запуску).

---

## Этап 0. Мета-промт и стартовый план

### 0.1. Мета-промт (роль кодового агента)

```
Ты — инженер-разработчик. Твоя задача — помочь мне выполнить домашнее задание по разработке автономного LLM-агента для многошаговых задач (World Challenge). У тебя есть доступ ко всем файлам проекта и возможность писать код и запускать команды.

Контекст задания:
- Агент получает вопрос на английском и набор инструментов (3–7 штук с описаниями и схемами параметров).
- Нужно самостоятельно выбирать последовательность действий, передавать результаты между инструментами, выполнять вычисления и возвращать короткий ответ.
- На задачу даётся до 10 вызовов инструментов и 30 минут.
- Сервер автоматически проверяет финальный ответ.
- Стартовое решение: https://github.com/spbuiinod2026/ChallengeBaseline
- В стартовом решении реализован LangChain-агент с create_agent и контрольный результат 53/100.
- Можно менять промпт, модель, архитектуру, использовать другой фреймворк или написать собственный цикл.
- Важно: не публиковать .env, сохранять .run.json, понимать архитектуру своего решения.

Работаем пошагово. После каждого шага я буду говорить, что делать дальше. Не перескакивай шаги без моего подтверждения.
```

**Результат:** Cline получил роль и контекст, начал работать пошагово.

### 0.2. Стартовый план (написан автором, передан Cline)

План состоял из 7 шагов: бутстрап → пробный прогон → наблюдаемость → анализ ошибок → улучшения (промпт, контроль бюджета, модель, нормализация) → финальный прогон → сдача. Инварианты: индивидуальная работа, не публиковать `.env`/`.run.json`, экономить бюджет, итерации на срезах (`--limit N`), финальный лучший прогон сдаётся отдельно.

**Решение по структуре репозитория:** клонировать `ChallengeBaseline` в подпапку `ai_agent/ChallengeBaseline/`, а служебные файлы (`README_OURS.md`, `ANALYSIS*.md`, `AI_AGENTS.md`, `runs/`) держать в `ai_agent/` — не смешивая с baseline.

---

## Этап 1. Бутстрап и пробный прогон

### 1.1. Шаг 1 — клонирование и окружение

```
Скачай стартовое решение из репозитория https://github.com/spbuiinod2026/ChallengeBaseline в текущую рабочую директорию.

Сделай следующее:
1. Выполни git clone https://github.com/spbuiinod2026/ChallengeBaseline.git
2. Перейди в папку ChallengeBaseline.
3. Проверь, что установлен uv. Если нет — установи.
4. Создай файл .env в корне проекта со следующим содержимым (подставь мой OpenAI-ключ, я его дам отдельно; пока оставь заглушку):

CHALLENGE_URL=https://2.27.2.47:8444
CHALLENGE_KEY=b2347f7612352a8e887982b701353d3fb9854b67ca389aa51bbc8854b7fbe5d0
OPENAI_API_KEY=<мой-ключ>
# при необходимости:
# LLM_MODEL=<модель>
# LLM_BASE_URL=<url>
# LLM_API_KEY=<ключ>

5. Убедись, что .env не попадёт в git (проверь .gitignore, при необходимости добавь .env).
6. Не запускай пока submit.py. Сначала покажи мне структуру проекта и содержимое README.md.
```

**Результат:** baseline склонирован в `ai_agent/ChallengeBaseline/`, окружение `uv` установлено, `.env.example` создан, `.env`/`.run.json`/`.venv/` игнорируются git.

### 1.2. Шаг 2 — разбор архитектуры baseline (без изменений кода)

```
Изучи файлы проекта и подготовь краткий отчёт:

1. Прочитай README.md, agent.py, submit.py, questions.md, tools.md.
2. Опиши:
   - как устроен стартовый агент (какой фреймворк, как вызывается модель, как обрабатываются tool calls);
   - где именно задаётся системный промпт и как формируется сообщение пользователя;
   - как submit.py получает задачи, отправляет ответы и управляет лимитами;
   - какие ограничения есть у стартового агента (лимит 10 запросов к модели на задачу, лимит 10 вызовов инструментов, таймаут 30 минут);
   - какие поля содержит .run.json и как он используется.
3. Выпиши все места, где можно повлиять на качество.
4. Не меняй код на этом шаге. Просто дай отчёт.
```

**Результат:** получен отчёт по архитектуре; выявлены точки влияния: системный промпт, модель, цикл обработки, обработка ошибок, формат ответа.

### 1.3. Шаг 2.5 — выбор модели (свой прокси)

Пользователь использует собственный OpenAI-совместимый прокси (`https://api.proxyapi.ru/v1`), не OpenRouter. Нужно проверить, что прокси поддерживает tool calling у GPT-6 Luna.

```
Модель выбрана: GPT-6 Luna (openai/gpt-6-luna) — она есть на моём прокси. Переходим к проверке прокси и Шагу 2.

Сначала — две проверки (без запуска submit.py):

1. Доступность сервера. Выполни:
   curl -s "$LLM_BASE_URL/models" -H "Authorization: Bearer $LLM_API_KEY" | head -c 2000
   Покажи ответ (ключ не свети). Убедись, что openai/gpt-6-luna есть в списке.

2. Tool calling + reasoning_effort. Важно: Chat Completions поддерживает function calling у GPT-6 Luna только при reasoning_effort="none". Проверь оба варианта минимальным запросом через openai-клиент:
   - запрос с tools=[get_weather] и без reasoning_effort — вернулись ли tool_calls?
   - запрос с tools=[get_weather] и reasoning_effort="none" — вернулись ли tool_calls?
   Покажи message.tool_calls (или его отсутствие) для обоих случаев.

Если tool calls работают (хотя бы при reasoning_effort="none"):

3. Создай ChallengeBaseline/.env на основе .env.example:
   CHALLENGE_URL=https://2.27.2.47:8444
   CHALLENGE_KEY=...
   LLM_BASE_URL=<мой URL с /v1>
   LLM_MODEL=openai/gpt-6-luna
   LLM_API_KEY=<мой ключ>
   OPENAI_API_KEY не задавай.

4. Проверь, как baseline задаёт reasoning_effort. Найди в agent.py (и в submit.py) место, где создаётся ChatOpenAI-клиент. Покажи фрагмент. Если reasoning_effort не задан явно — предложи, как выставить reasoning_effort="none". Не меняй код без моего подтверждения.

5. Если tool calls не работают ни в одном режиме — стоп, сообщи и покажи полный ответ.

Если всё ОК — запусти пробный прогон:
   cd ChallengeBaseline
   uv run submit.py --limit 3
ФИО и группу введи интерактивно (я скажу отдельно).
Покажи вывод по 3 задачам, статусы и содержимое .run.json (без секретов). Не сдавай прогон (--submit) и не создавай новый (--new).
```

**Результат:** прокси отдаёт `openai/gpt-6-luna`; tool calling работает и без `reasoning_effort`, и с любым из поддерживаемых значений. Решение: **оставить `reasoning_effort` по умолчанию** — рассуждения полезны для многошаговых цепочек. Первый пробный прогон: 2/3.

---

## Этап 2. Наблюдаемость (Шаг 3)

### 2.1. План трейсера (без кода)

```
Шаг 2 принят: прогон e15f56147b874caf9d06a29d51666a6a, 2/3, без ошибок. Переходим к Шагу 3 — трейсер/наблюдаемость. Цель: для каждой последующей задачи сохранять полный транскрипт (шаги агента, вызовы инструментов с аргументами и результатами, финальный ответ), чтобы на Шаге 4 разметить ошибки. Поведение агента не меняем — только обвязка.

Сначала покажи план (без кода):
1. Как будешь перехватывать: обёртка над инструментами + LangChain BaseCallbackHandler — или другой способ.
2. Куда пишешь: runs/run-<run_id>/task-<NNN>.json...
3. Формат JSON-трейса (схема).
4. Как включать/выключать: env-переменная TRACE=1 (по умолчанию выключено), чтобы финальный прогон не тратил диск/время.

Требования к реализации:
- Не менять сигнатуру build_agent(model, tools) и не ломать submit.py.
- Обёртка инструментов не должна менять аргументы/результаты и не должна добавлять лишних вызовов модели. Только логирование.
- runs/ добавить в .gitignore.
- Трейс писать до возврата ответа из агента (атомарно).
- Если final_answer не извлечён — явно писать final_answer: null и final_reason: "tool_call_limit" | "no_answer" | ...

Проверка после реализации (без траты попыток):
- Сделай test_tracer.py — прогон одного фиктивного вопроса с фиктивным инструментом и замоканной моделью.
- Только после этого — реальный прогон. Продолжи текущий прогон (не --new), добавь 2–3 задачи:
  cd ChallengeBaseline
  TRACE=1 ... uv run submit.py --limit 3
  Покажи листинг runs/, содержимое одного трейса, статусы.

Не сдавай прогон (--submit) и не создавай новый (--new). Начни с плана.
```

**Результат:** выбран `AgentMiddleware` из `langchain 1.5.0` (родная точка расширения), прокси `_TracedAgent` для exception-safety, `final_reason` с детектом `tool_call_limit` по префиксу `"Model call limits exceeded:"`.

### 2.2. Реализация трейсера

```
План принят, «ок». Реализуй tracer.py, правку agent.py, test_tracer.py, .gitignore — но перед этим и по ходу закрой следующие пункты:

1. Покажи код submit.py вокруг вызова agent — какие методы вызываются (invoke/stream/ainvoke/batch).
2. runs/ — в ChallengeBaseline/runs/. Создай ai_agent/.gitignore с .env, .run*, .venv/, runs/.
3. test_tracer.py — во временной директории (TRACE_DIR или tmp_path), чтобы не засорять реальный runs/.
4. Подтверди ModelCallLimitMiddleware: покажи inspect.getsource или фрагмент, что сообщение начинается с "Model call limits exceeded:".
5. Подтверди FakeMessagesListChatModel + bind_tools.
6. finalize идемпотентен: флаг _finalized, повторный вызов не пишет файл второй раз.
7. n_llm_calls при tool_call_limit: инжект AIMessage от ModelCallLimitMiddleware идёт через before_model, а не через wrap_model_call — счётчик может не расти. Детект final_reason == "tool_call_limit" по префиксу должен работать.
8. Прокси возвращает ровно то же, что agent.invoke (dict с messages).
9. config пробрасывается в self._agent.invoke(inputs, config, **kwargs).
10. TRACE=1 в фоне: используй env TRACE=1 uv run ... или export TRACE=1 перед nohup.
11. question_sha1 vs questions.md — проверь совпадение.
12. .env не логируется: grep -E "LLM_API_KEY|CHALLENGE_KEY|OPENAI_API_KEY" runs/ — пусто.
13. build_agent — сигнатура не меняется, submit.py — не меняется. git diff --stat.
14. test_tracer.py — все кейсы: (a) нормальный ответ, (b) final_reason == "tool_calls", (c) final_reason == "tool_call_limit", (d) исключение → final_reason == "error".

После зелёного теста — реальный прогон:
  cd ChallengeBaseline
  export TRACE=1
  printf 'Лукьянова Ангелина\n24.Б82-мм\n' | uv run submit.py --limit 3
Продолжит текущий прогон e15f5614… (без --new), без --submit.
```

**Результат:** `tracer.py` + `test_tracer.py` (7 кейсов); 5/6 трейсов (2 успеха, 1 провал); счётчики трейсера совпали с серверными `calls`. Найдена и исправлена ошибка `_next_seq` (писала `.counter` в ещё не созданный каталог).

### 2.3. Реальный прогон с трейсером

```
«Ок» на реальный прогон. Запускай:
  cd ChallengeBaseline
  export TRACE=1
  printf 'Лукьянова Ангелина\n24.Б82-мм\n' | uv run submit.py --limit 3

После запуска покажи:
1. ls -la runs/run-e15f56147b874caf9d06a29d51666a6a/
2. Содержимое одного трейса целиком (любого из новых; без секретов).
3. Статусы новых задач и calls — сравни с прошлым прогоном (2/3).
4. grep -rE "LLM_API_KEY|CHALLENGE_KEY|OPENAI_API_KEY" runs/ — пусто.
5. git check-ignore -v runs/ — ignored.
6. git status --short.

Плюс мелкое: добавь в docstring tracer.py пометку: «при final_reason == "tool_call_limit" значение n_llm_calls занижено на 1 — инжект AIMessage от ModelCallLimitMiddleware идёт через before_model, а не wrap_model_call».

Не сдавай прогон (--submit) и не создавай новый (--new). После этого — стоп, жди моей команды на Шаг 4.
```

**Результат:** 3 новые задачи (task-004 не решена, task-005 не решена, task-006 решена); счётчики совпали с сервером (5/7/5). Обе ошибки — форматные: `"2?"` вместо `"2"`, `"5 letters"` вместо `"5"`. Цепочка при этом верная. Это подтвердило гипотезу «ошибки формата» и определило приоритет Шага 5.

---

## Этап 3. Анализ (Шаг 4)

### 3.1. Таксономия + покрытие инструментами + разметка трейсов

```
Шаг 3 принят. Переходим к Шагу 4 — анализ и разметка.

Часть A — статическая таксономия по questions.md (все 100 вопросов).
Напиши скрипт analysis/taxonomy.py, который парсит questions.md и строит таблицу:
1. Тип преобразования в финале — lowercase_initial, letter_count, syllable_count, digit_sum, digit_product, year, day_of_week, number, name, yes_no, difference, sum, concat, other.
2. Длина цепочки — сколько «звеньев» в вопросе.
3. Тип отношений — father, mother, brother, sister, grandfather, architect, composer, author, collaborator, publisher, director, birth_year, death_year, building, work, project, other.
4. Ожидаемый формат ответа — single_char, single_number, single_word, date, yes_no, other.

Сохрани результат в ai_agent/ANALYSIS.md (раздел «Taxonomy») + analysis/taxonomy.json.

Часть B — сопоставление с tools.md.
Для каждого типа отношения/преобразования укажи, какие инструменты из tools.md его покрывают. Цель — увидеть «дыры».

Часть C — динамическая разметка 6 трейсов (server task 001–006).
1. Построй маппинг question_sha1 → server task_id из questions.md.
2. Для каждой из 6 задач заполни таблицу: server_task_id, success, calls, final_answer, expected_format, format_ok, chain_correct, error_category, notes.
3. Категории ошибок: format_mismatch, wrong_entity, wrong_relation, wrong_transform, tool_error_ignored, tool_call_limit, model_call_limit, no_answer, other.
4. Для каждой ошибки — цитата из трейса.

Артефакты: ai_agent/ANALYSIS.md, analysis/taxonomy.json, analysis/map_traces.py, analysis/error_analysis.json.
В конце ответа — 3–5 приоритетных выводов для Шага 5.
```

**Результат:** `other = 0`, `single_number = 66`, `single_word = 23`, `binary_string = 10`, `single_char = 1`. Обе проваленные трейсовые задачи — `format_mismatch` при верной цепочке. Приоритет №1 — пост-обработка формата.

---

## Этап 4. Улучшения (Шаг 5) — нормализация, промпт

### 4.1. `normalize.py` — пост-обработка финального ответа

```
Шаг 4 принят. Переходим к Шагу 5. Реализуем три вещи (все — с юнит-тестами), затем тест на свежем срезе --new --limit 15 с TRACE=1.

5.1. normalize.py — пост-обработка финального ответа

Новый модуль ChallengeBaseline/normalize.py:
- detect_format(question: str) -> Literal["number","word","binary","char","unknown"]
- normalize_answer(answer: str, question: str) -> str

Правила detect_format (регистронезависимо):
- binary — binary, 0s and 1s, 8-bit, eight-bit, bits, encoded, binary representation;
- char — initial, first letter, lowercase initial;
- number — how many, how much, what is the number, what is the count, sum of, product of, difference between, by how many, what year, how old, syllable count, number of, digit sum, digit product, total;
- word — what is the name, last name, first name, who is, which, what day of the week, what is the title;
- иначе unknown.

Правила normalize_answer (консервативно, при неоднозначности — возвращать исходный):
- unknown → answer.strip();
- number → извлечь первое число -?\d+(?:\.\d+)?; если чисел несколько — исходный; если числа нет — исходный;
- word → strip, снять кавычки "' , снять хвостовую пунктуацию .,;:!?; если несколько слов — первое; если пусто — исходный;
- binary → оставить только 0/1; если длина < 4 — исходный;
- char → первая буква [A-Za-z]; если в вопросе есть lowercase — .lower(); если буквы нет — исходный.

Юнит-тесты test_normalize.py — все кейсы:
  ("2?", "How many syllables...", "number") -> "2"
  ("5 letters", "By how many do...", "number") -> "5"
  ("2", "How many...", "number") -> "2"
  ("The answer is 42.", "How many...", "number") -> "42"
  ("-3", "By how many...", "number") -> "-3"
  ("3.14", "What is the...", "number") -> "3.14"
  ("Westbrook", "What is the last name...", "word") -> "Westbrook"
  ("\"Westbrook\"", "What is the last name...", "word") -> "Westbrook"
  ("Westbrook.", "What is the last name...", "word") -> "Westbrook"
  ("01010101", "What is the binary...", "binary") -> "01010101"
  ("0b01010101", "What is the binary...", "binary") -> "01010101"
  ("k", "What is the lowercase initial...", "char") -> "k"
  ("K", "What is the lowercase initial...", "char") -> "k"
  ("K", "What is the initial...", "char") -> "K"
  ("42", "What is the binary...", "binary") -> "42"
Покажи вывод теста.
```

**Результат:** `normalize.py` + `test_normalize.py` (15+12 кейсов), все зелёные. Найдено расхождение: `"0b01010101"` требовало снятия префикса перед фильтрацией 0/1 — исправлено.

### 4.2. Интеграция в `agent.py` + промпт

```
5.2. Интеграция в agent.py
Обернуть возвращаемый агент так, чтобы invoke пост-обрабатывал последнее AIMessage без tool_calls:
- question — из первого human-сообщения inputs["messages"];
- заменить content на normalize_answer(last.content, question) через model_copy(update={"content": ...}) (проверь наличие в langchain_core 1.5.0; иначе новый AIMessage с сохранением id, additional_kwargs, response_metadata);
- если content не изменился — не трогать;
- обёртка работает при TRACE=1 и TRACE=0; не ломать _TracedAgent;
- сигнатура build_agent(model, tools) не меняется, submit.py не трогаем;
- в трейс добавить raw_final_answer и normalized (bool).

5.3. Промпт
В системный промпт агента добавить (кратко):
- «Return only the final answer — no explanation, no extra words, no punctuation unless required by the format.»
- «If the question asks for a number, return only digits (and a leading minus if negative).»
- «If the question asks for a word or name, return only that word, without quotes or trailing punctuation.»
- «If the question asks for a binary string, return only 0s and 1s.»
- «If the question asks for an initial, return a single letter; lowercase if the question says 'lowercase'.»
- «If a tool returns an error or 'No data found', do not retry the same tool. Look at the available tools and try a different tool that could provide the same information.»

Покажи итоговый промпт (только добавленные строки + место вставки).
```

**Результат:** выбран вариант B обёрток (`_TracedAgent(_NormalizeAgent(agent))`) — трейсер пишет трейс один раз после нормализации, `raw_final_answer` сырой, `final_answer` нормализованный. Промпт: baseline на русском сохранён дословно, добавлены 6 строк на английском.

### 4.3. Тест на свежем срезе (`--new --limit 15`)

```
5.4. Бэкап и тестовый срез
1. cp ChallengeBaseline/.run.json ChallengeBaseline/.run.json.bak-e15f5614.
2. Запусти новый прогон:
   cd ChallengeBaseline
   export TRACE=1
   printf 'Лукьянова Ангелина\n24.Б82-мм\n' | env TRACE=1 uv run submit.py --new --limit 15
3. Покажи: новый run_id; статусы 15 задач + calls; итог X/15, среднее calls, число normalized == True, число format_mismatch; один пример трейса с normalized == True; один пример с final_reason != null.
4. Не сдавай (--submit).
```

**Результат:** **14/15**. Промпт починил task-004/005 (`"2?"`/`"5 letters"` → чистые `"2"`/`"5"`, `normalized=False` — модель сама дала чистый ответ). Единственный провал — **регрессия от `char`-нормализации**: task-007 (вопрос «Give the two lowercase letters together»), сырой `"os"`, нормализация обрезала до `"o"`.

---

## Этап 5. Фикс `char` (Шаг 6)

### 5.1. Сузить `char`-правило + страховка `detect_format`

```
Переходим к Шагу 6 — фикс char + валидация на свежем срезе.

6.1. Фикс normalize.py — char
В normalize_answer для char:
- s = answer.strip();
- если len(s) == 1 and s.isalpha(): .lower() если в вопросе есть lowercase/lower case, иначе вернуть s;
- иначе — вернуть answer без изменений (не обрезать, не вытаскивать первую букву).

Добавь в test_normalize.py кейсы:
  ("K", "What is the lowercase initial...", "char") -> "k"
  ("k", "What is the lowercase initial...", "char") -> "k"
  ("os", "What are the last letter of the first name and the first letter of the surname... Give the two lowercase letters together.", "char") -> "os"
  ("os", "Give the two lowercase letters together.", "char") -> "os"
  ("K ", "What is the lowercase initial...", "char") -> "k"
  ("K.", "What is the lowercase initial...", "char") -> "K."

6.2. Страховка detect_format (опционально).
Добавь в word-ключи (или в char-исключения): letters together, two letters, three letters, concatenate, combined, joined. Если ломает существующие кейсы — не делай.

6.3. Проверка.
1. uv run python test_normalize.py — ALL PASSED.
2. uv run python test_tracer.py — ALL PASSED (7 кейсов).
3. git diff --stat — submit.py без изменений.
4. Стоп. Покажи вывод тестов и дифф normalize.py.
```

**Результат:** `char` теперь консервативный (трогает только одиночную букву), `_CONCAT_KEYWORDS` подавляет `char`-детект до `word`. Регрессия task-007 закрыта двойной защитой.

### 5.2. Валидация на свежем срезе

```
6.4. После «ок»:
1. cp ChallengeBaseline/.run.json ChallengeBaseline/.run.json.bak-e8a1837e.
2. cd ChallengeBaseline && export TRACE=1 && printf 'Лукьянова Ангелина\n24.Б82-мм\n' | env TRACE=1 uv run submit.py --new --limit 15.
3. Если RemoteProtocolError — продолжай без --new, зафиксируй.
4. Покажи: новый run_id, статусы 15 задач + calls, итог X/15, среднее calls, число normalized == True, все провалы с цитатами, один пример трейса с normalized == True.
5. Не сдавай (--submit).
Ожидание: 15/15 или 14/15. Если <13/15 — стоп, анализируем.
```

**Результат:** **15/15**, регрессия устранена, `normalized == True` — 0 (промпт чинит формат до пост-обработки), дублей `question_sha1` нет. Транзиентный `RemoteProtocolError` восстановлен без `--new`.

---

## Этап 6. Финальный прогон (Шаг 7)

### 6.1. Полный прогон 100 задач

```
Шаг 6.4 принят: 15/15. Переходим к Шагу 7 — финальный полный прогон.

7.1. Подготовка
1. cp ChallengeBaseline/.run.json ChallengeBaseline/.run.json.bak-77354a01.
2. Убедись, что runs/ не разрастётся: du -sh ChallengeBaseline/runs/.
3. Проверь git diff submit.py — пусто.

7.2. Запуск полного прогона (в фоне)
cd ChallengeBaseline
printf 'Лукьянова Ангелина\n24.Б82-мм\n' | nohup env TRACE=1 uv run submit.py --new > /tmp/full_run.log 2>&1 &
echo $! > /tmp/full_run.pid
Проверь через sleep 30 && tail -50 /tmp/full_run.log, что стартовал.

7.3. Мониторинг (не блокируйся на 8 часов)
Периодически: tail -20 /tmp/full_run.log, ps -p $(cat /tmp/full_run.pid), GET /runs/<run_id>.

7.4. Если RemoteProtocolError / процесс упал
- Проверь tail -100 лога.
- Продолжи без --new: nohup env TRACE=1 uv run submit.py > /tmp/full_run2.log 2>&1 &
- Зафиксируй: номер задачи, текст ошибки, что это транзиентный сбой.
- Повторяй до done.

7.5. После done
1. Покажи: run_id финального прогона; X/100, среднее calls, число success=1; число normalized == True; все провалы с цитатами; submitted_at.
2. Проверь лидерборд: GET /leaderboard. Покажи позицию.
3. Не запускай --new повторно без «ок». Если <53 — обсудим.

7.6. Что НЕ делать
- Не менять модель, reasoning_effort, submit.py.
- Не запускать --submit вручную (авто-сдача при done).
- Не удалять runs/ — это аудит финального прогона.
```

**Результат:** **90/100**, avg 4.64 calls, авто-сдача сработала, **rank 17 / 20**, 42 балла. Три транзиентных `RemoteProtocolError` нейтрализованы резюмами. 10 провалов: 9 `wrong_answer` + 1 `tool_call_limit` (task-079).

---

## Этап 7. Разбор провалов (Шаг 8)

### 7.1. Разбор 10 провалов + предложение фиксов + документы

```
Шаг 7 принят: 90/100, rank 17. Переходим к Шагу 8 — разбор 10 провалов и подготовка фиксов.

8.1. Разбор 10 провалов по трейсам (без изменений кода)
Для каждой из 10 проваленных задач (task-026, 027, 035, 037, 053, 070, 079, 084, 097, 100) найди соответствующий трейс. Заполни таблицу: task, question (кратко), final_answer, expected, error_category, цепочка верна?, какой шаг сломался, цитата.

Категории: wrong_entity, wrong_relation, wrong_transform, tool_error_ignored, tool_call_limit, other.

Особое внимание:
- task-079 (tool_call_limit) — покажи последние 3 шага трейса: на каком инструменте зациклился.
- task-026, 035, 084, 100 (числа/годы) — правильную ли сущность нашёл и правильную ли арифметику применил.
- task-027 (binary 01100101) — правильный ли символ.
- task-037, 053, 070 (подсчёты) — использовал ли инструмент или считал вручную.
- task-097 (kt) — тот ли основатель/спонсор.

Сохрани разбор в ai_agent/ANALYSIS_ERRORS.md.

8.2. Предложи фиксы (без реализации)
3–5 точечных фиксов, отсортированных по ожидаемому эффекту:
- run_limit — поднять ModelCallLimitMiddleware(run_limit=10) → 12–15.
- Промпт — если агент считает вручную вместо инструмента, или выбирает не тот инструмент.
- Нормализация — если ответ правильный по сути, но не в формате.
- Архитектура — если агент зацикливается.

Для каждого фикса: что меняем, где, ожидаемый эффект, риск.

8.3. Стоп. Покажи разбор и список фиксов. Не реализуй фиксы и не запускай новый прогон.

8.4. Параллельно — подготовка документов для сдачи
1. ai_agent/README_OURS.md — архитектура нашего решения + инструкция по запуску.
2. ai_agent/AI_AGENTS.md — история промтов (кратко: Шаги 1–7).
3. Проверь, что .env, .run.json, runs/ не в git.
```

**Результат:** 5 `tool_error_ignored` (data-gap), 3 `wrong_transform`, 1 `tool_call_limit`, 1 `other`. Предложены фиксы F1–F5; рекомендованы F1+F2 (низкий риск): `run_limit` 10→13 и промпт про инструменты вместо ручного счёта.

---

## Этап 8. Фиксы F1+F2 (Шаг 9)

### 8.1. Применить фиксы и проверить

```
8.1. Применить фиксы (без запуска прогона):
- F1. run_limit 10 → 13 в agent.py (ModelCallLimitMiddleware(run_limit=10, exit_behavior="end") → run_limit=13).
- F2. Промпт — использовать инструменты, не считать в уме. В SYSTEM_PROMPT добавить:
  - «If a dedicated tool exists for the required extraction, counting, sum, or transformation, call it instead of computing mentally.»
  - «Verify first vs last, distinct vs ordered, and letter vs word before answering.»
- F3 (опционально): не зацикливаться и не выдумывать:
  - «Do not repeat the same tool call with the same arguments. If two different tools return empty results, try one more alternative approach; if still empty, return the most likely answer.»
  - «Do not substitute real-world facts for missing dataset data — if the dataset has no data, say so or return the most likely answer.»
  Риск средний. Если сомневаешься — пропусти F3, сделай только F1+F2.

9.2. Проверка перед запуском:
1. uv run python test_normalize.py — ALL PASSED.
2. uv run python test_tracer.py — ALL PASSED.
3. git diff --stat — submit.py без изменений.
4. Стоп. Покажи диффы и вывод тестов. Жди «ок» перед 9.3.
```

**Результат:** F1+F2 применены; F3 — частично (anti-loop + anti-hallucination; «give-up» клаузу пропустили, т.к. 5 `tool_error_ignored` — это recovery failures, а не «надо сдаться»).

### 8.2. Валидация на срезе

```
9.3. Валидация на свежем срезе (после «ок»):
- cp ChallengeBaseline/.run.json ChallengeBaseline/.run.json.bak-889dd529.
- cd ChallengeBaseline && export TRACE=1 && printf 'Лукьянова Ангелина\n24.Б82-мм\n' | env TRACE=1 uv run submit.py --new --limit 15.
- Если RemoteProtocolError — продолжай без --new, зафиксируй.
- Покажи: новый run_id, статусы 15 задач + calls, итог X/15, среднее calls, все провалы с цитатами.
- Не сдавай (--submit).
- Ожидание: 15/15 или 14/15. Если <13/15 — стоп, анализируем.
```

**Результат:** **15/15**, регрессий нет, `final_reason == null` у всех трейсов (F1 работает — циклов нет). Среднее `calls` выросло с 4.64 до 5.13 (ожидаемо от F2).

### 8.3. Полный прогон 9.4

```
9.4. Полный прогон (после «ок» на 9.3):
1. cp ChallengeBaseline/.run.json ChallengeBaseline/.run.json.bak-ba6cc985.
2. cd ChallengeBaseline
   printf 'Лукьянова Ангелина\n24.Б82-мм\n' | nohup env TRACE=1 uv run submit.py --new > /tmp/full_run_final.log 2>&1 &
3. Проверь sleep 30 && tail -50 /tmp/full_run_final.log.
4. Мониторинг периодический. При RemoteProtocolError — резюм без --new.
5. При done авто-сдача сработает сама. --submit вручную не запускай.
6. После done покажи: run_id; X/100, среднее calls; число normalized == True; все провалы с цитатами; submitted_at; позицию на лидерборде.
7. Не запускай --new повторно без «ок». Если результат <90 — не паникуем: лучший 90/100 уже сдан.
```

**Результат:** **89/100**, avg 5.21 calls. 5 транзиентных обрывов (против 3 в baseline) → шум. Починены 4 задачи (027, 070, 084, 100), потеряны 5 (3 data-gap + 2 шумовых). Лидерборд держит лучший (90/100).

---

## Этап 9. Финальный прогон B + финализация (Шаг 10)

### 9.1. Ещё один прогон B + документы

```
9.4 принят: 89/100, шум от 5 обрывов. Лучший 90/100 (889dd529) сдан и не потерян. Решение: B — ещё один полный прогон без изменений кода, затем финализация.

10.1. Бэкап и запуск B
1. cp ChallengeBaseline/.run.json ChallengeBaseline/.run.json.bak-ee8d2da3.
2. cd ChallengeBaseline
   printf 'Лукьянова Ангелина\n24.Б82-мм\n' | nohup env TRACE=1 uv run submit.py --new > /tmp/full_run_b.log 2>&1 &
3. Проверь sleep 30 && tail -50 /tmp/full_run_b.log.
4. Мониторинг периодический. При RemoteProtocolError — резюм без --new.
5. При done авто-сдача сработает сама.

10.2. После done
Покажи: run_id; X/100, среднее calls; число normalized == True; все провалы с цитатами; submitted_at; позицию на лидерборде.

10.3. Финализация документов (параллельно, пока идёт прогон)
1. Проверь ai_agent/README_OURS.md — обнови, если нужно: лучший = 90/100, последний = 89/100, новый B-прогон. Инструкция по запуску актуальна.
2. Проверь ai_agent/AI_AGENTS.md — добавь раздел «Шаг 10».
3. Проверь чек-лист сдачи: код агента и файлы запуска; инструкция; история ИИ-агентов; .env/.run.json/.run.json.bak-*/runs/ — не в git.
4. Покажи git status --short и git check-ignore -v .env .run.json runs/.

10.4. После отчёта
- Если B ≥ 91 — отлично, фиксируем как лучший.
- Если B ≤ 90 — стоп, принимаем 90/100 как финал, никаких новых прогонов.
- Не запускай --new повторно без «ок».
```

**Результат:** **93/100** (новый лучший), avg 4.89 calls, 43.39 балла, rank 27. 7 провалов: 4 data-gap, 2 wrong_transform, 1 infra-expired (машина перезагрузилась на ~80-й задаче; task-080 стал `expired`). Обрывов `RemoteProtocolError` в B не было — именно это дало +4 задачи к 89-му прогону.

---

## Приложение A. Handoff-промты для новых чатов Cline

По мере роста контекста Cline переходили на новый чат. Каждый раз стартовый промт содержал: текущее состояние (проект, модель, ФИО/группа, активный run_id, что готово), следующий шаг (что нужно сделать), инварианты (что нельзя трогать), критерий стопа.

### A.1. Handoff #2 (после Шага 4)

Содержал: проект, ФИО/группа, активный прогон `e15f5614` (3/6, не сдан), `tracer.py`/`test_tracer.py` готовы, `ANALYSIS.md` + `analysis/*.json` готовы, таксономия (single_number 66, single_word 23, binary_string 10, single_char 1). Следующий шаг — 5.1 (`normalize.py`) → 5.2–5.3 (интеграция + промпт) → 5.4 (`--new --limit 15`).

### A.2. Handoff #3 (после Шага 5.4)

Содержал: новый активный прогон `e8a1837e` (14/15, не сдан), `normalized == True` — 2 трейса, единственный провал — регрессия `char`-нормализации (task-007: `"os"` → `"o"`). Следующий шаг — 6.1–6.3 (фикс `char`) → 6.4 (`--new --limit 15`).

### A.3. Handoff #4 (после Шага 8)

Содержал: лучший прогон `889dd529` (90/100, сдан, rank 17), разбор 10 провалов (5 `tool_error_ignored`, 3 `wrong_transform`, 1 `tool_call_limit`, 1 `other`), документы готовы (`README_OURS.md`, `AI_AGENTS.md`, `ANALYSIS_ERRORS.md`). Следующий шаг — 9.1–9.2 (F1+F2) → 9.3 (`--new --limit 15`) → 9.4 (полный прогон).

---

## Приложение B. Инварианты, которых придерживались

- `.env`, `.run.json`, `.run.json.bak-*`, `runs/` — локально, не в git (`git check-ignore` подтверждает).
- `submit.py` — не трогали ни на одном шаге.
- `build_agent(model, tools)` — сигнатура не менялась.
- Модель (`openai/gpt-6-luna`) и `reasoning_effort` — не менялись.
- `TRACE` по умолчанию выключен; `TRACE=1` — для валидации и полного прогона (не мешает, проверено).
- При `RemoteProtocolError`/`ConnectError` — резюм без `--new` (не жжём новый прогон).
- `--submit` вручную не запускали — авто-сдача при `done`.
- Приоритет №1 — success rate; приоритет №2 — calls (не влияет на баллы, только на tie-break).

---

## Итоговая динамика прогонов

| № | run_id | Результат | avg calls | Сдан | Комментарий |
|---|---|---|---|---|---|
| 1 | `e15f5614…` | 3/6 (срез) | — | нет | baseline, 2/3 + 1 задача |
| 2 | `e8a1837e…` | 14/15 (срез) | 4.87 | нет | после `normalize` + промпта, 1 регрессия `char` |
| 3 | `77354a01…` | 15/15 (срез) | 4.93 | нет | после фикса `char` |
| 4 | `889dd529…` | **90/100** | 4.64 | **да** | первый полный; **rank 17, 42.0 балла** |
| 5 | `ee8d2da3…` | 89/100 | 5.21 | да | после F1+F2, 5 обрывов → шум |
| 6 | `ba6cc985…` | 15/15 (срез) | 5.13 | нет | валидация F1+F2 |
| 7 | `bd6e0346…` | **93/100** | 4.89 | **да** | B-прогон; **rank 27, 43.39 балла** |
