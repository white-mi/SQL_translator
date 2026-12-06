# Внешний корпус: реальное Greenplum-SQL с GitHub против baseline / c1 / c3

Пять публичных production-скриптов Greenplum/PostgreSQL (октан аналитики: оконные функции,
NLP-биграммы, массивы/JSONB, DDL), отобраны по критериям «нетривиально, 50–260 строк,
исполнимо на генеративных данных без проприетарных расширений». Источники — открытые репо
(лицензии open-source; тексты скриптов в репозиторий не копируются, только эта сводка):

| Источник | Что в нём |
|---|---|
| `wenshao/sql-dialects` — window analytics | оконки: ROWS BETWEEN, LAG/LEAD, ранги, PERCENTILE_CONT, MEDIAN |
| `cantzakas/gptext_usecase` | NLP-конвейер: UNNEST в self-join, array_agg(ORDER BY), madlib-шаг |
| `wenshao/sql-dialects` — array/map/struct | TEXT[], ARRAY_*, `@>`, ANY, JSONB `->`/`->>`, CREATE TYPE |
| `ClickHouse/ClickBench` (deepgreen) | широкий DDL бенчмарка + EXTERNAL/INDEX |
| `RunningJon/outsourcer` | утилитарный ETL-DDL реального инструмента |

## Методика

`skill/harness/corpus_run.py`: сиды генерируются на PostgreSQL, **переводятся тем же
решателем** и поднимаются на Trino в его схеме; скрипт исполняется пооператорно на обеих
сторонах; результаты SELECT-ов сравниваются с выравниванием по номеру оператора
(упавший оператор не сдвигает пары). Отчёт — JSON рядом с прогоном.

## Результаты (генеративные сиды, PostgreSQL 16 + Trino 483/Iceberg)

| Скрипт | baseline | c1_best (cand-30) | c3_best (correlated-unnest) |
|---|---|---|---|
| window-аналитика (8 SELECT) | 5/6 сравнимых + **семантическая ошибка** | **6/6** | **6/6** |
| bigram NLP (1 сравнимый; madlib-хвост падает на исходном PG) | 0/1, таблицы != | **1/1, таблицы =** | 1/1, = |
| массивы/JSONB (11 SELECT) | 1/1 | 1/1 | 1/1 |
| DDL clickbench | таблицы != | таблицы = | таблицы = |
| DDL outsourcer | таблицы = | таблицы = | таблицы = |

Главный факт: **baseline ошибается семантически на реальном чужом скрипте** —
`ROUND(AVG(x) OVER (…), 2)` даёт в Trino `121` вместо `120.5` (bare `DECIMAL(38,0)`
отбрасывает дробную часть). Правило cand-27/28 (`DECIMAL(38,10)`), выращенное ареной,
ошибку закрывает: чемпионы дают точные 6/6. Семантических ошибок у c1 и c3 на корпусе — ноль.

## Классы, не покрытые никем (план доработок, не в скоупе навыка)

- `PERCENTILE_CONT … WITHIN GROUP`, `MEDIAN` — рендер SQLGlot не исполняется на Trino (кандидат в upstream-issues);
- `SERIAL PRIMARY KEY` в DDL — Iceberg не поддерживает; остальные запросы по таблице падают;
- PG-литералы массивов `'{a,b}'` в INSERT, оператор `@>`, `CREATE TYPE` + ROW, JSONB в CTAS;
- extension-функции (madlib), `EXTERNAL TABLE`, `CREATE INDEX`, psql-метакоманды;
- побочный эффект DECIMAL-правила: scale текста (`120.5` vs `120.5000000000`) — семантически равно, заметно текстовым diff-ам.
