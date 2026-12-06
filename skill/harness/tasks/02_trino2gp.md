Файл `input/02_trino_report.sql` содержит Trino-скрипт: таблица events, наполнение и отчёт
report_tr с функциями if/year/split/transform/array_join.

Переведи этот скрипт на PostgreSQL: вызови инструмент translate_sql с аргументами
script_path="input/02_trino_report.sql", source_dialect="trino", target_dialect="postgres",
output_path="out/02_trino_report_gp.sql". Затем прочитай полученный файл и скажи, во что
превратились функции Trino, которых нет в PostgreSQL. Больше ничего делать не нужно.
