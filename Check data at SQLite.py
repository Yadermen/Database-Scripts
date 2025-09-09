import sqlite3
import sys
import os
from tabulate import tabulate


def get_database_path():
    """Запрашивает путь к базе данных SQLite"""
    while True:
        db_path = input("Введите путь к файлу базы данных SQLite: ").strip()

        if not db_path:
            print("Путь не может быть пустым. Попробуйте снова.")
            continue

        if not os.path.exists(db_path):
            print(f"Файл '{db_path}' не найден. Проверьте путь и попробуйте снова.")
            continue

        if not db_path.lower().endswith(('.db', '.sqlite', '.sqlite3')):
            confirm = input(f"Файл '{db_path}' не имеет расширения SQLite. Продолжить? (y/n): ")
            if confirm.lower() not in ['y', 'yes', 'д', 'да']:
                continue

        return db_path


def get_database_connection(db_path):
    """Подключение к базе данных SQLite"""
    try:
        conn = sqlite3.connect(db_path)
        return conn
    except sqlite3.Error as e:
        print(f"Ошибка подключения к базе данных: {e}")
        sys.exit(1)


def get_all_tables_with_counts(conn):
    """Получает все таблицы и количество записей в них"""
    cursor = conn.cursor()

    # Получаем список всех таблиц (исключая системные)
    tables_query = """
    SELECT name 
    FROM sqlite_master 
    WHERE type='table' 
    AND name NOT LIKE 'sqlite_%'
    ORDER BY name;
    """

    try:
        cursor.execute(tables_query)
        tables = cursor.fetchall()

        table_info = []

        for (table,) in tables:
            # Получаем количество записей в каждой таблице
            count_query = f'SELECT COUNT(*) FROM "{table}";'
            try:
                cursor.execute(count_query)
                count = cursor.fetchone()[0]

                # Получаем количество столбцов
                columns_query = f'PRAGMA table_info("{table}");'
                cursor.execute(columns_query)
                columns = cursor.fetchall()
                column_count = len(columns)

                table_info.append([table, count, column_count])
            except sqlite3.Error as e:
                table_info.append([table, f"Ошибка: {e}", "N/A"])

        return table_info

    except sqlite3.Error as e:
        print(f"Ошибка при выполнении запроса: {e}")
        return []
    finally:
        cursor.close()


def get_database_info(conn):
    """Получает общую информацию о базе данных"""
    cursor = conn.cursor()

    try:
        # Размер базы данных
        cursor.execute("PRAGMA page_count;")
        page_count = cursor.fetchone()[0]

        cursor.execute("PRAGMA page_size;")
        page_size = cursor.fetchone()[0]

        db_size = page_count * page_size

        # Версия SQLite
        cursor.execute("SELECT sqlite_version();")
        sqlite_version = cursor.fetchone()[0]

        return {
            'size': db_size,
            'version': sqlite_version
        }
    except sqlite3.Error:
        return None
    finally:
        cursor.close()


def format_size(size_bytes):
    """Форматирует размер в человекочитаемый вид"""
    for unit in ['B', 'KB', 'MB', 'GB']:
        if size_bytes < 1024.0:
            return f"{size_bytes:.2f} {unit}"
        size_bytes /= 1024.0
    return f"{size_bytes:.2f} TB"


def main():
    """Основная функция"""
    print("=" * 60)
    print("АНАЛИЗАТОР SQLite БАЗЫ ДАННЫХ")
    print("=" * 60)

    # Запрашиваем путь к базе данных
    db_path = get_database_path()

    print(f"\nПодключение к базе данных: {db_path}")

    # Подключение к базе данных
    conn = get_database_connection(db_path)

    # Получаем общую информацию о БД
    db_info = get_database_info(conn)

    if db_info:
        print(f"Размер базы данных: {format_size(db_info['size'])}")
        print(f"Версия SQLite: {db_info['version']}")

    print("\nПолучение информации о таблицах...")

    # Получаем информацию о таблицах
    table_info = get_all_tables_with_counts(conn)

    if table_info:
        headers = ["Таблица", "Количество записей", "Количество столбцов"]
        print("\n" + "=" * 60)
        print("ИНФОРМАЦИЯ О ТАБЛИЦАХ")
        print("=" * 60)
        print(tabulate(table_info, headers=headers, tablefmt="grid"))

        # Подсчет общей статистики
        total_tables = len(table_info)
        total_records = sum([row[1] for row in table_info if isinstance(row[1], int)])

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