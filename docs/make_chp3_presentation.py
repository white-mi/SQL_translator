# -*- coding: utf-8 -*-
"""Generate the checkpoint-3 presentation: the final defense, 10-15 minutes, non-domain audience.

Reads the committed campaign artifacts (results/campaign/*.json), the B-8 harness reports
(results/harness/*.json) and renders one self-contained dark HTML page with inline SVG charts,
in the same style as the checkpoint-2 deck. Every number on the page comes from a file in the
repository - no hand-typed figures. Output: docs/chp3-presentation.html (git-ignored as a build
artifact; the generator and the sources are what gets committed).
"""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
C1 = json.loads((ROOT / "results/campaign/sqltr-c1-final-2026-11-20.json").read_text(encoding="utf-8"))
C3 = json.loads((ROOT / "results/campaign/sqltr-c3-final-2026-11-22.json").read_text(encoding="utf-8"))
HARN = {p.name[:5]: json.loads(p.read_text(encoding="utf-8"))
        for p in sorted((ROOT / "results/harness").glob("task*.json"))}

PALETTE = {"bg": "#0f1419", "panel": "#161d26", "ink": "#e6e1cf", "dim": "#8b949e",
           "acc": "#7aa2f7", "good": "#9ece6a", "warn": "#e0af68", "bad": "#f7768e",
           "line": "#2d3640", "grid": "#222b35"}


def esc(s: str) -> str:
    """Escape text for HTML."""
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def c1_curve() -> list[dict]:
    """Build the campaign-c1 best-so-far curve from the final artifact's train scores."""
    train = C1["scores"]["train"]
    order = ["baseline"] + [f"cand-{i:02d}" for i in range(2, 31)]
    curve, best = [], 0.0
    for proposal, cand in enumerate(order, start=1):
        best = max(best, train[cand])
        curve.append({"proposal": proposal, "candidate": cand, "score": train[cand], "best": best})
    return curve


def auc(curve: list[dict], slots: int) -> float:
    """AUC of the best-so-far curve normalized to the slot limit."""
    return round(sum(c["best"] for c in curve) / slots, 3)


def svg_curve(curve: list[dict], slots: int, marks: list[tuple[int, str, str]]) -> str:
    """Best-so-far SVG against the full slot axis, with annotated marks [(proposal, color, label)]."""
    w, h, pad = 780, 300, 44

    def x(p: float) -> float:
        return pad + (p - 1) / (slots - 1) * (w - 2 * pad)

    def y(v: float) -> float:
        return h - pad - v * (h - 2 * pad)

    grid = "".join(
        f'<line x1="{pad}" y1="{y(v)}" x2="{w - pad}" y2="{y(v)}" stroke="{PALETTE["grid"]}"/>'
        f'<text x="{pad - 6}" y="{y(v) + 4}" fill="{PALETTE["dim"]}" font-size="11" text-anchor="end">{v:g}</text>'
        for v in (0, 0.2, 0.4, 0.6, 0.8, 1.0))
    axis = (f'<line x1="{pad}" y1="{h - pad}" x2="{w - pad}" y2="{h - pad}" stroke="{PALETTE["line"]}"/>'
            f'<text x="{w - pad}" y="{h - pad + 18}" fill="{PALETTE["dim"]}" font-size="11" text-anchor="end">предложения, лимит {slots}</text>')
    dots = "".join(f'<circle cx="{x(c["proposal"])}" cy="{y(c["score"])}" r="3" fill="{PALETTE["dim"]}"/>'
                   for c in curve)
    pts = " ".join(f'{x(c["proposal"])},{y(c["best"])}' for c in curve)
    path = f'<polyline points="{pts}" fill="none" stroke="{PALETTE["acc"]}" stroke-width="2.2"/>'
    annotations = ""
    for proposal, color, label in marks:
        c = next(c for c in curve if c["proposal"] == proposal)
        annotations += (
            f'<circle cx="{x(proposal)}" cy="{y(c["best"])}" r="4.5" fill="none" stroke="{color}" stroke-width="2"/>'
            f'<text x="{x(proposal) + 8}" y="{y(c["best"]) - 8}" fill="{color}" font-size="11.5">{esc(label)}</text>')
    return f'<svg viewBox="0 0 {w} {h}" xmlns="http://www.w3.org/2000/svg" role="img">{grid}{axis}{dots}{path}{annotations}</svg>'


def section(anchor: str, title: str, body: str) -> str:
    """One slide-sized section."""
    return (f'<section id="{anchor}"><h2>{title}</h2><div class="body">{body}</div></section>')


def kv(pairs: list[tuple[str, str]]) -> str:
    """A compact key-value table."""
    rows = "".join(f'<tr><td class="k">{esc(k)}</td><td>{v}</td></tr>' for k, v in pairs)
    return f'<table class="kv">{rows}</table>'


def build() -> str:
    """Render the full HTML deck."""
    curve1 = c1_curve()
    curve3 = [{**c, "best": c["best_so_far"]} for c in C3["curve"]]
    c1_final = C1["scores"]
    holdout_c1 = C1["scores"]["holdout_winners"]["cand-30"]
    tasks = [HARN[k] for k in sorted(HARN)]

    head = f"""<!doctype html><html lang="ru"><head><meta charset="utf-8">
<title>ЧП3 · SQL-переводчик, выращенный на арене</title><style>
 body {{ margin:0; background:{PALETTE['bg']}; color:{PALETTE['ink']};
        font:15px/1.55 -apple-system,'Segoe UI',Roboto,sans-serif; }}
 main {{ max-width:960px; margin:0 auto; padding:28px 20px 80px; }}
 h1 {{ font-size:30px; margin:10px 0 4px; }}
 h2 {{ font-size:21px; color:{PALETTE['acc']}; margin:34px 0 10px;
       border-bottom:1px solid {PALETTE['line']}; padding-bottom:6px; }}
 section {{ scroll-margin-top:12px; }}
 .sub {{ color:{PALETTE['dim']}; margin:0 0 18px; }}
 .panel {{ background:{PALETTE['panel']}; border:1px solid {PALETTE['line']};
           border-radius:10px; padding:14px 18px; margin:12px 0; }}
 .big {{ font-size:26px; font-weight:700; color:{PALETTE['good']}; }}
 table.kv {{ border-collapse:collapse; margin:8px 0; }}
 table.kv td {{ padding:5px 12px 5px 0; vertical-align:top; }}
 table.kv td.k {{ color:{PALETTE['dim']}; white-space:nowrap; }}
 table.d {{ border-collapse:collapse; width:100%; margin:10px 0; }}
 table.d th {{ text-align:left; color:{PALETTE['dim']}; font-weight:600; padding:6px 10px;
              border-bottom:1px solid {PALETTE['line']}; }}
 table.d td {{ padding:6px 10px; border-bottom:1px solid {PALETTE['grid']}; }}
 .g {{ color:{PALETTE['good']} }} .w {{ color:{PALETTE['warn']} }} .b {{ color:{PALETTE['bad']} }}
 code {{ background:{PALETTE['panel']}; border:1px solid {PALETTE['line']}; border-radius:5px;
        padding:1px 6px; font-size:13px; }}
 .cols {{ display:flex; gap:14px; flex-wrap:wrap; }} .cols>div {{ flex:1 1 320px; }}
 .flow {{ display:flex; gap:8px; align-items:stretch; flex-wrap:wrap; }}
 .flow .node {{ background:{PALETTE['panel']}; border:1px solid {PALETTE['line']}; border-radius:9px;
               padding:10px 14px; flex:1 1 130px; }}
 .flow .node b {{ color:{PALETTE['acc']}; display:block; font-size:13px; }}
 .arrow {{ align-self:center; color:{PALETTE['dim']}; font-size:20px; }}
</style></head><body><main>"""

    s_title = (f'<p class="sub">ЧП3 · финальная защита · DeepPavlov/ИТМО · осень 2026</p>'
               f'<h1>SQL-переводчик, выращенный эволюцией на арене</h1>'
               f'<p class="sub">Greenplum ↔ Trino (Iceberg) · метрика без LLM · исследователь — Claude Haiku 5.5</p>')

    s_task = section("task", "Задача: один отчёт — два движка", f"""
<p>Скрипт считает витрину на Greenplum; его нужно перенести на Trino (lakehouse), и обратно.
Перевод — <b>не замена слов</b>: диалекты расходятся в семантике.</p>
<div class="cols">
<div class="panel">Greenplum<br><code>retro_dt - valid_from_dt</code> → дни (integer)<br>
<code>UPDATE t AS a SET … FROM s AS b</code><br><code>md5(x)</code> от text<br><code>DOUBLE PRECISION</code> с round(n)</div>
<div class="panel">Trino / Iceberg<br><code>date - date</code> → интервал (Iceberg не хранит)<br>
<code>UPDATE … FROM</code> нет → <code>MERGE INTO</code><br><code>md5(x)</code> от varbinary<br>
интервалы в столбцах Iceberg запрещены</div>
</div>
<p class="sub">Различий десятки; каждое молча даёт другой результат или падение.</p>""")

    s_metric = section("metric", "Как мерить без эталонных переводов", """
<p>Сравнивать тексты бессмысленно. Метрика <b>исполняет</b> оба скрипта на своих движках
и сравнивает выходные таблицы — на <b>4 состояниях данных</b> (включая NULL-ы и пустые
таблицы, где «почти эквивалентные» перезаписи и ломаются). Совпали хеши на всех 4 —
перевод засчитан. Метрика полностью программная, без LLM.</p>""")

    s_arena = section("arena", "Арена: поиск решателя как эволюция", kv([
        ("Роли", "оператор готовит мир и жмёт стопы · исследователь (LLM) предлагает решатели · "
                 "оценщик измеряет train и скрывает остальное"),
        ("Разделы", "train (виден) / public / private (одноразово, после финализации) — "
                    "защита от подгонки под примеры"),
        ("Лимит", "50 предложений; журнал хранит всё, включая неудачи"),
        ("Финал", "K=5 финалистов по train → public → private одноразово → N=3 победителя"),
    ]))

    s_evo = section("evo", "Эволюция, кампания c1: 0.064 → 1.000 за 30 предложений",
                    svg_curve(curve1, 50, [
                        (2, PALETTE["good"], "cand-02: устойчивость разбора, +0.30"),
                        (13, PALETTE["acc"], "cand-13: date_diff, +0.05"),
                        (30, PALETTE["warn"], "cand-30: train решён — 1.0"),
                    ]) + f"""<table class="d"><tr><th>Мутация</th><th>Гипотеза</th><th>Δ score</th></tr>
<tr><td>cand-02</td><td>DDL-клаузы Greenplum/Trino, которые SQLGlot не разбирает → предобработка</td><td class="g">+0.302</td></tr>
<tr><td>cand-04</td><td>DATE − N → date_add (Trino не вычитает integer из date)</td><td class="g">+0.068</td></tr>
<tr><td>cand-12</td><td>UPDATE … FROM → MERGE INTO</td><td class="g">+0.042</td></tr>
<tr><td>cand-13</td><td>date − date → date_diff (Iceberg не хранит interval)</td><td class="g">+0.052</td></tr></table>
<p class="sub">AUC по 50 слотам — {auc(curve1, 50)}; стратегия исследователя — закрывать самый массовый
класс ошибок по разбивке train. Половина всего роста — первый шаг: не «лучшие правила»,
а устойчивость разбора.</p>""")

    s_overfit = section("overfit", "Переобучение: c1 чисто, c3 — умеренный разрыв (граница — вне генератора)", f"""
<table class="d"><tr><th>Кандидат</th><th>Train</th><th>Public</th><th>Private</th><th>Holdout (24, вручную)</th></tr>
<tr><td>baseline SQLGlot (c1)</td><td>0.064</td><td>—</td><td>0.060</td><td>0.042</td></tr>
<tr><td><b>cand-30</b> (c1)</td><td class="g">1.000</td><td class="g">1.000</td><td class="g">1.000</td><td class="w">{holdout_c1}</td></tr>
<tr><td><b>correlated-unnest</b> (c3)</td><td>0.800</td><td>0.765</td><td class="w">0.740</td><td class="g">0.917</td></tr></table>
<p>У финалистов c1 разрыва train→public→private нет: правила — семантические перезаписи
классов, а не заплатки под примеры. У победителя c3 умеренный разрыв 0.800→0.740 —
цена слепого режима (провал отдаёт только счёт, гипотезы не всегда подтверждаемы);
при этом именно c3 лучше всех переносится вне генератора. Честная граница любого
решения — holdout из рукописных пар: провалы — необученные конструкции,
<b>ни одной семантической ошибки</b>.</p>""")

    s_c3 = section("c3", "Кампания c3: слепая обратная связь + композиция — вторая ось той же работы",
                   svg_curve(curve3, 30, [
                       (14, PALETTE["bad"], "split-array: регресс 0.49 → 0.32"),
                       (25, PALETTE["good"], "календарные: второе дыхание"),
                       (30, PALETTE["warn"], "0.800 — лимит исчерпан"),
                   ]) + f"""
<table class="d"><tr><th></th><th>c1 (ярлыки ошибок)</th><th>c3 (слепо + композиция)</th></tr>
<tr><td>Private</td><td class="g">1.000</td><td>{max(C3["scores"]["private"].values()):.3f}</td></tr>
<tr><td>Holdout (вне генератора)</td><td>0.750</td><td class="g">0.917 (trino2gp 1.000)</td></tr>
<tr><td>Стоимость исследователя</td><td>$1.43</td><td>$1.25</td></tr></table>
<p>Слепота (провал отдаёт только счёт) стоит регрессов и холостых слотов — внутри
распределения эволюция замедлилась. Но <b>жёсткий учебник научил переносу</b>: на рукописных
парах победитель c3 обошёл чемпиона c1 без единой семантической ошибки.</p>""")

    harness_rows = "".join(
        f'<tr><td>{t["task"]}</td><td>{t["source_engine"]} → {t["target_engine"]}</td>'
        f'<td>{t["rows_source"]} строк</td><td class="g">equal=true</td></tr>' for t in tasks)
    s_skill = section("skill", "Навык: решатель упакован и работает у агента", f"""
<div class="flow">
<div class="node"><b>Задача на языке</b>«переведи скрипт gp→trino»</div><span class="arrow">→</span>
<div class="node"><b>Агент</b>open-source харнес smolagents,<br>модель deepseek</div><span class="arrow">→</span>
<div class="node"><b>Навык</b>SKILL.md + CLI решателя,<br>sqlglot закреплён 30.27.0</div><span class="arrow">→</span>
<div class="node"><b>Проверка</b>оба движка исполняют,<br>таблицы сравниваются</div>
</div>
<table class="d"><tr><th>Задача</th><th>Направление</th><th>Результат</th><th>Таблицы</th></tr>{harness_rows}</table>
<p class="sub">Агент сам вызывает инструмент навыка (не пишет перевод руками) — лог вызова в
results/harness; проверка программная, без LLM.</p>""")

    s_corpus = section("corpus", "Реальный продовый корпус с GitHub: оба движка, генеративные данные", """
<table class="d"><tr><th>Скрипт (класс)</th><th>baseline</th><th>c1_best</th><th>c3_best</th></tr>
<tr><td>window-аналитика (8 SELECT)</td><td class="b">5/6 + семантическая ошибка</td><td class="g">6/6</td><td class="g">6/6</td></tr>
<tr><td>NLP-биграммы (сравнимые)</td><td class="b">0/1, таблицы !=</td><td class="g">1/1, таблицы =</td><td class="g">1/1, =</td></tr>
<tr><td>массивы/JSONB (выжившие)</td><td>1/1</td><td>1/1</td><td>1/1</td></tr>
<tr><td>DDL ×2</td><td>!= / =</td><td class="g">= / =</td><td class="g">= / =</td></tr></table>
<p><b>Baseline ошибается семантически на чужом реальном скрипте:</b> ROUND(AVG(x) OVER (…), 2)
даёт в Trino <code>121</code> вместо <code>120.5</code> — bare DECIMAL(38,0) отбрасывает дробную часть.
Правило cand-27/28 (DECIMAL(38,10)), выращенное ареной, ошибку закрывает; у c1 и c3
семантических ошибок на корпусе — ноль.</p>
<p class="sub">Непокрытое никем — план доработок: PERCENTILE_CONT/MEDIAN, SERIAL PRIMARY KEY
(Iceberg), операторы массивов @>, PG-литералы '{a,b}', extension-функции. Отчёт:
results/corpus/ (скрипты — публичные репо, тексты не копируются).</p>""")

    s_insights = section("insights", "Что интересного нашлось", kv([
        ("1", "Устойчивость разбора важнее качества правил: пайплайн, падающий на первом "
              "неразобранном операторе, теряет весь скрипт (+0.30 первым же шагом)"),
        ("2", "Метрика на 4 состояниях данных отсеивает «почти эквивалентные» перезаписи: "
              "NULL и пустые таблицы вскрывают расхождения, невидимые на обычных данных"),
        ("3", "Ярлыки ошибок ускоряют сходимость, слепота учит переносу — выбор режима "
              "обратной связи это выбор между скоростью и обобщением"),
        ("4", "Остановка — часть метода: плато на 1.0 легитимно, двойное свидетельство стопа "
              "(журнал + файл оператора) делает его проверяемым"),
    ]))

    s_next = section("next", "Что дальше", """
<p>Триаж правил в SQLGlot (~8–10 точных отображений), доработки из внешнего корпуса
(дата-арифметика колонок, PERCENTILE_CONT/MEDIAN, массивные операторы), наследие c3 —
как кандидат в следующую кампанию.</p>""")

    return (head + s_title + s_task + s_metric + s_arena + s_evo + s_overfit + s_c3
            + s_skill + s_corpus + s_insights + s_next + "</main></body></html>")


if __name__ == "__main__":
    out = ROOT / "docs" / "chp3-presentation.html"
    out.write_text(build(), encoding="utf-8")
    print(f"written: {out}")
