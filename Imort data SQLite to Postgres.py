import sqlite3
import psycopg2
import os
import logging
from typing import List, Dict, Any

# Настройка логирования
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

POSTGRES_CONFIG = {
    "host": os.getenv("DB_HOST", "localhost"),
    "port": int(os.getenv("DB_PORT", 5432)),
    "user": os.getenv("DB_USER", "bot_user"),
    "password": os.getenv("DB_PASSWORD", "secure_password_123"),
    "database": os.getenv("DB_NAME", "debt_bot")
}


def get_sqlite_path() -> str:
    """Запрашивает путь к SQLite базе данных у пользователя"""
    while True:
        path = input("Введите путь к SQLite базе данных: ").strip()
        if not path:
            print("Путь не может быть пустым!")
            continue
        if not os.path.exists(path):
            print(f"Файл {path} не найден!")
            continue
        return path


def get_foreign_key_dependencies(sqlite_path: str, tables: List[str]) -> List[str]:
    """Определяет порядок обработки таблиц на основе foreign key зависимостей"""
    conn = sqlite3.connect(sqlite_path)
    cursor = conn.cursor()

    dependencies = {}

    for table in tables:
        dependencies[table] = set()
        cursor.execute(f"PRAGMA foreign_key_list({table});")
        foreign_keys = cursor.fetchall()

        for fk in foreign_keys:
            referenced_table = fk[2]  # referenced table
            if referenced_table in tables:
                dependencies[table].add(referenced_table)

    conn.close()

    # Топологическая сортировка
    sorted_tables = []
    visited = set()
    temp_visited = set()

    def visit(table):
        if table in temp_visited:
            # Циклическая зависимость - просто добавляем
            return
        if table in visited:
            return

        temp_visited.add(table)

        for dependency in dependencies.get(table, []):
            if dependency not in visited:
                visit(dependency)

        temp_visited.remove(table)
        visited.add(table)
        sorted_tables.append(table)

    for table in tables:
        if table not in visited:
            visit(table)

    return sorted_tables


def get_sqlite_tables(sqlite_path: str) -> List[str]:
    """Получает список всех таблиц из SQLite базы данных"""
    conn = sqlite3.connect(sqlite_path)
    cursor = conn.cursor()

    cursor.execute("SELECT name FROM sqlite_master WHERE type='table';")
    tables = [row[0] for row in cursor.fetchall()]

    conn.close()
    return tables


def get_table_schema(sqlite_path: str, table_name: str) -> List[Dict[str, Any]]:
    """Получает схему таблицы из SQLite"""
    conn = sqlite3.connect(sqlite_path)
    cursor = conn.cursor()

    cursor.execute(f"PRAGMA table_info({table_name});")
    columns = cursor.fetchall()

    schema = []
    for col in columns:
        schema.append({
            'name': col[1],
            'type': col[2],
            'notnull': col[3],
            'default': col[4],
            'pk': col[5]
        })

    conn.close()
    return schema


def sqlite_to_postgres_type(sqlite_type: str) -> str:
    """Преобразует типы данных SQLite в PostgreSQL"""
    type_mapping = {
        'INTEGER': 'INTEGER',
        'REAL': 'REAL',
        'TEXT': 'TEXT',
        'BLOB': 'BYTEA',
        'NUMERIC': 'NUMERIC',
        'BOOLEAN': 'BOOLEAN',
        'DATETIME': 'TIMESTAMP',
        'DATE': 'DATE',
        'TIME': 'TIME'
    }

    sqlite_type = sqlite_type.upper()

    # Проверяем точные совпадения
    if sqlite_type in type_mapping:
        return type_mapping[sqlite_type]

    # Проверяем частичные совпадения
    if 'INT' in sqlite_type:
        return 'INTEGER'
    elif 'CHAR' in sqlite_type or 'TEXT' in sqlite_type:
        return 'TEXT'
    elif 'REAL' in sqlite_type or 'FLOAT' in sqlite_type or 'DOUBLE' in sqlite_type:
        return 'REAL'
    elif 'BLOB' in sqlite_type:
        return 'BYTEA'
    else:
        return 'TEXT'  # По умолчанию


def create_postgres_table(pg_cursor, table_name: str, schema: List[Dict[str, Any]]):
    """Создает таблицу в PostgreSQL"""
    columns = []
    primary_keys = []

    for col in schema:
        col_def = f'"{col["name"]}" {sqlite_to_postgres_type(col["type"])}'

        if col['notnull'] and not col['pk']:
            col_def += ' NOT NULL'

        if col['default'] is not None:
            col_def += f' DEFAULT {col["default"]}'

        if col['pk']:
            primary_keys.append(f'"{col["name"]}"')

        columns.append(col_def)

    # Добавляем PRIMARY KEY constraint
    if primary_keys:
        columns.append(f'PRIMARY KEY ({", ".join(primary_keys)})')

    create_query = f'CREATE TABLE IF NOT EXISTS "{table_name}" ({", ".join(columns)});'

    logger.info(f"Создаем таблицу {table_name}")
    logger.debug(f"SQL: {create_query}")

    pg_cursor.execute(create_query)


def migrate_table_data(sqlite_path: str, pg_cursor, table_name: str):
    """Мигрирует данные из SQLite таблицы в PostgreSQL"""
    sqlite_conn = sqlite3.connect(sqlite_path)
    sqlite_cursor = sqlite_conn.cursor()

    # Получаем все данные из SQLite таблицы
    sqlite_cursor.execute(f'SELECT * FROM "{table_name}"')
    rows = sqlite_cursor.fetchall()

    if not rows:
        logger.info(f"Таблица {table_name} пуста")
        sqlite_conn.close()
        return

    # Получаем схему таблицы для определения типов колонок
    sqlite_cursor.execute(f'PRAGMA table_info("{table_name}");')
    column_info = sqlite_cursor.fetchall()

    columns = []
    boolean_columns = set()

    for col in column_info:
        col_name = col[1]
        col_type = col[2].upper()
        columns.append(col_name)

        # Определяем булевые колонки
        if 'BOOLEAN' in col_type or col_type == 'BOOL':
            boolean_columns.add(col_name)

    # Очищаем существующие данные в PostgreSQL (опционально)
    pg_cursor.execute(f'TRUNCATE TABLE "{table_name}" CASCADE;')

    # Подготавливаем запрос для вставки
    placeholders = ', '.join(['%s'] * len(columns))
    column_names = ', '.join([f'"{col}"' for col in columns])
    insert_query = f'INSERT INTO "{table_name}" ({column_names}) VALUES ({placeholders})'

    # Преобразуем данные для корректной вставки
    converted_rows = []
    for row in rows:
        converted_row = []
        for i, value in enumerate(row):
            col_name = columns[i]
            if col_name in boolean_columns and value is not None:
                # Преобразуем 0/1 в False/True для булевых колонок
                converted_row.append(bool(value))
            else:
                converted_row.append(value)
        converted_rows.append(tuple(converted_row))

    # Вставляем данные пакетами
    batch_size = 1000
    total_rows = len(converted_rows)

    for i in range(0, total_rows, batch_size):
        batch = converted_rows[i:i + batch_size]
        pg_cursor.executemany(insert_query, batch)
        current_count = min(i + batch_size, total_rows)
        logger.info(f"Перенесено {current_count} из {total_rows} записей в таблицу {table_name}")

    sqlite_conn.close()


def migrate_sqlite_to_postgres():
    """Основная функция миграции"""
    # Запрашиваем путь к SQLite базе
    sqlite_db_path = get_sqlite_path()
    print(f"Используется SQLite база: {sqlite_db_path}")

    try:
        # Подключение к PostgreSQL
        pg_conn = psycopg2.connect(**POSTGRES_CONFIG)
        pg_cursor = pg_conn.cursor()
        pg_conn.autocommit = False

        logger.info("Подключение к PostgreSQL успешно")

        # Временно отключаем проверку foreign key для миграции
        pg_cursor.execute("SET session_replication_role = replica;")
        logger.info("Отключены foreign key constraints для миграции")

        # Получаем список таблиц из SQLite
        tables = get_sqlite_tables(sqlite_db_path)
        logger.info(f"Найдено таблиц в SQLite: {len(tables)}")

        # Определяем правильный порядок обработки на основе foreign key зависимостей
        tables = get_foreign_key_dependencies(sqlite_db_path, tables)

        for table_name in tables:
            logger.info(f"Обрабатываем таблицу: {table_name}")

            try:
                # Получаем схему таблицы
                schema = get_table_schema(sqlite_db_path, table_name)

                # Создаем таблицу в PostgreSQL
                create_postgres_table(pg_cursor, table_name, schema)

                # Мигрируем данные
                migrate_table_data(sqlite_db_path, pg_cursor, table_name)

                # Коммитим изменения для каждой таблицы
                pg_conn.commit()
                logger.info(f"Таблица {table_name} успешно перенесена")

            except Exception as e:
                logger.error(f"Ошибка при обработке таблицы {table_name}: {e}")
                pg_conn.rollback()
                continue

        # Включаем обратно foreign key constraints
        pg_cursor.execute("SET session_replication_role = DEFAULT;")
        logger.info("Включены обратно foreign key constraints")

        pg_cursor.close()
        pg_conn.close()
        logger.info("Миграция завершена!")

    except psycopg2.Error as e:
        logger.error(f"Ошибка PostgreSQL: {e}")
    except Exception as e:
        logger.error(f"Общая ошибка: {e}")


if __name__ == "__main__":
    migrate_sqlite_to_postgres()