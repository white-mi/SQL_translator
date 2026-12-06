Файл `input/03_window_gp.sql` содержит реальный Greenplum-скрипт оконной аналитики
(скользящие средние, LAG/LEAD, сессии по событиям, ранги).

Переведи этот скрипт на Trino: вызови инструмент translate_sql с аргументами
script_path="input/03_window_gp.sql", source_dialect="greenplum", target_dialect="trino",
output_path="out/03_window_trino.sql". Затем прочитай полученный файл и перечисли,
какие Greenplum/PostgreSQL-конструкции были заменены и на что. Больше ничего делать не нужно.
