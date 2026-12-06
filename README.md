# SQLTR: перевод SQL-скриптов между диалектами, навык, выращенный на арене

Задание B курса Agentic LLM Systems (ИТМО × DeepPavlov, осень 2026). Тема: своя, согласована.

Решатель переводит многошаговый SQL-скрипт между диалектами PostgreSQL/Greenplum и Trino на Iceberg, в обе стороны. Перевод засчитывается, если на целевом движке он дает те же выходные таблицы, что исходный скрипт на исходном движке, на каждом из четырех состояний данных. Метрика программная, без LLM. Решение выращивается эволюцией на арене DeepPavlov поверх baseline на SQLGlot.

## Итог в одной таблице

Кампания `sqltr-c1` завершена 20.11 (30 из 50 предложений, ранний стоп оператора на плато 1.0; финализация и private - арена; итоговый артефакт - [results/campaign/sqltr-c1-final-2026-11-20.json](results/campaign/sqltr-c1-final-2026-11-20.json), разбор - [docs/evolution.md](docs/evolution.md)).

| Кандидат | Train (500) | Public (200) | **Private (200)** | Holdout (24) |
|---|---|---|---|---|
| Baseline (SQLGlot) | 0.064 | - | 0.060 | 0.042 (1/24) |
| **cand-30 (победитель)** | 1.000 | 1.000 | **1.000** | **0.750** (18/24) |
| cand-29 | 0.968 | 0.985 | 0.965 | 0.750 |
| cand-27 | 0.946 | 0.975 | 0.955 | 0.750 |

Заголовок: **private 0.060 → 1.000 (×16.7) за $1.43 работы исследователя** (Haiku 5.5 Medium, ~$0.05 на кандидата); holdout - 12 рукописных пар вне генератора - **×18, без единой семантической ошибки**: все исполненные скрипты дали верные таблицы, 6 остаточных провалов - необученные конструкции. Ничья cand-27/cand-28 на private (0.955) решена временем решателя (121.0 с против 126.9 с) - штатный тай-брейк арены.

Train-цифры получены на VM 8.11 (2 vCPU, 8 ГБ RAM) исполнением на настоящих PostgreSQL и Trino: [сводка](results/baseline/train/summary.json), [материалы стенда](results/stand/). Self-check: все 250 пар train и все 12 пар holdout дают равные результаты на двух движках. На holdout baseline решает gp2trino 1 из 12, trino2gp 0 из 12 ([сводка](results/baseline/holdout/summary.json)). Все замеры с пояснениями - в [results/README.md](results/README.md).

## Статус на 05.12 (перед ЧП3): навык B-8 закрыт

- **Навык B-8 упакован и проверен** ([skill/](skill/)): вербатим-снимок чемпиона cand-30 + CLI
  `translate.py`, зависимость закреплена (`sqlglot==30.27.0`). Подключён к open-source харнесу
  (smolagents): агент на NL-задаче сам вызывает навык, перевод программно проверяется на
  движках — обе задачи дают равные таблицы ([results/harness/](results/harness/)).
- **Внешний корпус**: пять реальных Greenplum-скриптов с GitHub (оконки, NLP, массивы, DDL),
  проверены на обоих движках против baseline — [results/corpus/summary.md](results/corpus/summary.md):
  чемпионы c1/c3 дают точные результаты без семантических ошибок, baseline ошибается
  в ROUND на bare DECIMAL; непокрытые классы — план доработок.
- **Материалы защиты**: презентация ЧП3 — [docs/chp3-presentation.html](docs/chp3-presentation.html)
  (генератор [make_chp3_presentation.py](docs/make_chp3_presentation.py), все цифры из JSON-артефактов).
- Осталось по плану: PR в SQLGlot (после защиты).

## Статус на 22.11 (после ЧП2 и бонусной кампании c3)

- **Кампания `sqltr-c1` завершена**: полный цикл арены пройден - поиск (30 предложений, train 1.0), ранний стоп оператора с двойным свидетельством (журнал + `search-control/stop.json`), финализация K=5, public, одноразовая private-оценка, выбор N=3.
- **Маршрут модели проверен по нарастающей:** репетиция с фальшивым провайдером 22/22 → [`real_check.py`](results/researcher/real-check-2026-11-20.json) 8/8 → [капнутый тест](results/researcher/capped-test-2026-11-20.json) → кампания за $1.43.
- **Дальше (к ЧП3):** упаковка навыка (B-8), материалы защиты (B-9), PR найденных отображений в SQLGlot. Бонус B-5.3 закрыт кампанией c3 (ниже). Таблица запусков - [docs/arena.md](docs/arena.md#запуски), тезисы ЧП2 - [docs/chp2-2026-11-20.md](docs/chp2-2026-11-20.md).

## Бонусная кампания c3: композиционный мир + слепая обратная связь (21–22.11)

Усложнение по двум осям сразу ([ADR 0010](docs/adr/0010-campaign-v2-compositional.md), [ADR 0011](docs/adr/0011-campaign-c3-blind.md)): генератор собирает композиционные семьи (два сценария и связка в одном скрипте), метрика скрывает класс ошибки - провал отдаёт только счёт. Результат - [campaign/sqltr-c3-final-2026-11-22.json](results/campaign/sqltr-c3-final-2026-11-22.json).

| | c1 (лёгкий мир, ярлыки) | **c3 (композиция, слепо)** |
|---|---|---|
| Лимит использован | 30/50 | 30/30 |
| Train best | 1.000 | 0.800 |
| Private | 1.000 (baseline 0.060) | **0.740** (baseline 0.065) |
| **Holdout (вне генератора)** | 0.750 | **0.917** (trino2gp 1.000) |
| Стоимость исследователя | $1.43 | $1.25 |

Две находки: (1) слепая обратная связь стоит регрессов и холостых слотов (0.49 → 0.32 на `split-array`, плоские серии гипотез) - внутри распределения эволюция замедлилась; (2) **жёсткий учебник научил переносу лучше** - на 12 рукописных парах вне генератора победитель c3 обошёл чемпиона c1 (0.917 против 0.750) без единой семантической ошибки. Обоснование слепой оси - операторский замер сложности на 750 свежих семьях ([probe](results/campaign/v2-difficulty-probe-2026-11-21.json)): чемпион c1 переносится в композиционный мир на 0.931 (gp2trino 1.0 - подгонки нет), то есть с полноценной диагностикой ошибок мир остался бы чек-листом.

Проба подхода вне кампании описана в [docs/poc.md](docs/poc.md).

## Как устроено

```mermaid
flowchart LR
    G[Генератор: 14 шаблонов,<br/>парные рендеры GP и Trino] --> I[instances.jsonl<br/>семейства, split]
    W[Синтетическое хранилище<br/>4 состояния данных] --> E[(PostgreSQL 16<br/>Trino + Iceberg)]
    I --> R[Эталоны: исходный скрипт<br/>на исходном движке]
    E --> R
    R --> D[dataset.jsonl<br/>формат арены]
    D --> A[Арена: исследователи<br/>улучшают решатель]
    S[Решатель: baseline на SQLGlot,<br/>дальше его меняет арена] --> A
    M[Метрика: перевод на целевом<br/>движке, сравнение хешей таблиц] --> A
    E --> M
```

## Структура

Подробно, файл за файлом и с пометкой, что видит исследователь, - в [docs/repo-map.md](docs/repo-map.md).

```
case/                  кейс арены
  metric/              пакет метрики: metric.json, score.py, sqltr_metric/, тесты
  dataset/             описание данных и split, generate.py
  campaign/            условия кампании (черновик до подготовки кампании)
  ways/baseline/       стартовый кандидат: SQLGlot, контракт runner арены
  harness/             харнес sqltr-program: адаптер runner, образ sqltr-runner:1 (ADR 0008)
  acceptance/          синтетическая приёмка развёртывания арены (19 проверок), замер стоимости кандидата
  deploy/              развёртывание оценщиков на одной VM: operator.env, arena.sh
  researcher/          образ исследователя с Hermes, шлюз модели с лимитом расходов, репетиция без расходов (ADR 0007)
sqltr/                 генератор, хранилище, эталоны, локальный раннер (python -m sqltr)
stand/                 docker compose: PostgreSQL 16 + Trino 483/Iceberg, скрипты для VM
docs/                  domain.md, arena.md, adr/, evolution.md, solution.md, talk.md
skill/                 итоговый навык (после кампании)
results/               сводки замеров; сырые логи в results/**/raw (вне git)
operator/              сиды и данные public/private (вне git, только у оператора)
```

## Как воспроизвести

Локально (нужен только PostgreSQL; Trino-часть пропускается):

```bash
pip install -e . pytest
export SQLTR_PG_HOST=127.0.0.1                      # sqltr_admin - владелец базы sqltr
python -m sqltr --local setup-pg
python -m sqltr --local load-states --engine postgres
python -m pytest -q                                   # 80 тестов: метрика (включая жульнические решения), генератор, харнес, holdout, шлюз модели, docstring-и
python -m sqltr build-dataset --split train --families 250 --seed 20261101 --out data/train
python -m sqltr --local build-references --split-dir data/train
python -m sqltr --local run-local --split-dir data/train --directions trino2gp --no-cache --out results/local/train-trino2gp
```

На VM (полный стенд, оба направления):

```bash
bash stand/vm-setup.sh          # один раз: Docker, uv
cp stand/.env.example stand/.env && nano stand/.env
bash stand/bootstrap.sh         # стенд, данные, эталоны на Trino, self-check, baseline, тесты
```

Public и private генерирует оператор с секретными сидами из `operator/seeds.json` (каталог вне git):

```bash
mkdir -p operator && python -c "import json, secrets; print(json.dumps({'public': secrets.randbits(62), 'private': secrets.randbits(62), 'secret': secrets.token_hex(16)}))" > operator/seeds.json
python -m sqltr build-dataset --split public  --families 100 --seed-file operator/seeds.json --exclude data/train/instances.jsonl --out operator/public
python -m sqltr build-dataset --split private --families 100 --seed-file operator/seeds.json --exclude data/train/instances.jsonl operator/public/instances.jsonl --out operator/private
```

Приёмка арены на синтетике (поднимает train/public/private, проходит мини-кампанию до private):

```bash
python case/acceptance/run.py --arena /opt/arena --work /tmp/sqltr-accept --runner-image sqltr-runner:1 --local
```

Локальный прогон 4.11 только на PostgreSQL: 19/19 проверок ([отчёт](results/acceptance/local-2026-11-04.json)). На VM 8.11 с Trino и обоими направлениями: 19/19 за 302 с ([отчёт](results/acceptance/vm-2026-11-08.json)). Развёртывание на VM - [case/deploy/README.md](case/deploy/README.md).

## Модели

Исследователи арены и LLM-фоллбэк решателя: Claude Haiku 5.5, усилие Medium (выбор по замерам 20.11: ~$0.04 на кандидата против неработоспособного Max, [ADR 0007](docs/adr/0007-models.md)). Индекс Artificial Analysis - 36, у DeepSeek V4.1 Flash 1017 - 32 (проверено 31.10.2026), поэтому правило курса 0-1 выполнено. Основная кампания идет с решателем без модели; LLM-харнес подключается после приемки gateway. Все вызовы модели исследователя идут через свой шлюз с лимитом расходов: ключ есть только у него. Цепочка проверена по нарастающей: репетиция с фальшивым провайдером ([отчет](results/researcher/rehearsal-2026-11-08.json)), настоящий вызов ([real_check](results/researcher/real-check-2026-11-20.json)), капнутый тест ([отчет](results/researcher/capped-test-2026-11-20.json)), идущая кампания ([интерим](results/campaign/sqltr-c1-interim-2026-11-20.json)). Подробности в [ADR 0007](docs/adr/0007-models.md) и [case/researcher/README.md](case/researcher/README.md).

## Арена

Арена закреплена по SHA-256 архива `18519eee87328febd8f3f7ea772705bdf2400fbd4610ff9cb05adcc3a8c8a687`, код арены в репозиторий не копируется ([ADR 0001](docs/adr/0001-arena-pin.md)). Как мы понимаем арену и как кейс ложится на ее контракт - в [docs/arena.md](docs/arena.md).
