import psycopg2
import sys
import os
from tabulate import tabulate

POSTGRES_CONFIG = {
    "host": os.getenv("DB_HOST", "localhost"),
    "port": int(os.getenv("DB_PORT", 5432)),
    "user": os.getenv("DB_USER", "bot_user"),
    "password": os.getenv("DB_PASSWORD", "secure_password_123"),
    "database": os.getenv("DB_NAME", "debt_bot")
}


def get_database_connection():
    """Настройка подключения к базе данных"""
    try:
        conn = psycopg2.connect(**POSTGRES_CONFIG)
        return conn
    except psycopg2.Error as e:
        print(f"Ошибка подключения к базе данных: {e}")
        sys.exit(1)


def get_all_tables_with_counts(conn):
    """Получает все таблицы и количество записей в них"""
    cursor = conn.cursor()

    # Получаем список всех таблиц (исключая системные схемы)
    tables_query = """
    SELECT table_schema, table_name 
    FROM information_schema.tables 
    WHERE table_type = 'BASE TABLE' 
    AND table_schema NOT IN ('information_schema', 'pg_catalog', 'pg_toast')
    ORDER BY table_schema, table_name;
    """

    try:
        cursor.execute(tables_query)
        tables = cursor.fetchall()

        table_info = []

        for schema, table in tables:
            # Получаем количество записей в каждой таблице
            count_query = f'SELECT COUNT(*) FROM "{schema}"."{table}";'
            try:
                cursor.execute(count_query)
                count = cursor.fetchone()[0]
                table_info.append([schema, table, count])
            except psycopg2.Error as e:
                table_info.append([schema, table, f"Ошибка: {e}"])

        return table_info

    except psycopg2.Error as e:
        print(f"Ошибка при выполнении запроса: {e}")
        return []
    finally:
        cursor.close()


def main():
    """Основная функция"""
    print("Подключение к PostgreSQL...")

    # Подключение к базе данных
    conn = get_database_connection()

    print("Получение информации о таблицах...")

    # Получаем информацию о таблицах
    table_info = get_all_tables_with_counts(conn)

    if table_info:
        headers = ["Схема", "Таблица", "Количество записей"]
        print("\n" + "=" * 60)
        print("ИНФОРМАЦИЯ О ТАБЛИЦАХ В БАЗЕ ДАННЫХ")
        print("=" * 60)
        print(tabulate(table_info, headers=headers, tablefmt="grid"))

        # Подсчет общей статистики
        total_tables = len(table_info)
        total_records = sum([row[2] for row in table_info if isinstance(row[2], int)])

        print(f"\nОбщая статистика:")
        print(f"Всего таблиц: {total_tables}")
        print(f"Общее количество записей: {total_records:,}")
    else:
        print("Таблицы не найдены или произошла ошибка")

    # Закрываем соединение
    conn.close()
    print("\nСоединение с базой данных закрыто.")


if __name__ == "__main__":
    main()