Файл `input/01_gp_report.sql` содержит Greenplum-скрипт: он создаёт и наполняет таблицы
customers и orders, обновляет одну строку через UPDATE ... FROM и собирает отчёт в таблицу
report_gp (дата-арифметика и md5-хеш внутри).

Переведи этот скрипт на Trino: вызови инструмент translate_sql с аргументами
script_path="input/01_gp_report.sql", source_dialect="greenplum", target_dialect="trino",
output_path="out/01_gp_report_trino.sql". Затем прочитай полученный файл и перечисли,
какие Greenplum-конструкции были заменены и на что. Больше ничего делать не нужно.
