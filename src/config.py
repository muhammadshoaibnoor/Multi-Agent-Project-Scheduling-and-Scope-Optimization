import os
import mysql.connector


def _read_win_user_env(name: str) -> str | None:
    if os.name != "nt":
        return None
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as key:
            value, _ = winreg.QueryValueEx(key, name)
            return str(value)
    except OSError:
        return None


def _read_mysql_var(env_value: str | None, name: str, default: str) -> str:
    if env_value is not None:
        return env_value
    fallback = _read_win_user_env(name)
    return fallback if fallback is not None else default


def get_mysql_config() -> dict:
    host = _read_mysql_var(os.environ.get("MYSQL_HOST"), "MYSQL_HOST", "localhost")
    port_raw = _read_mysql_var(os.environ.get("MYSQL_PORT"), "MYSQL_PORT", "3306")
    user = _read_mysql_var(os.environ.get("MYSQL_USER"), "MYSQL_USER", "root")
    password = _read_mysql_var(os.environ.get("MYSQL_PASSWORD"), "MYSQL_PASSWORD", "")
    database = _read_mysql_var(os.environ.get("MYSQL_DATABASE"), "MYSQL_DATABASE", "project_scheduling")
    try:
        port = int(port_raw)
    except ValueError:
        port = 3306
    return {
        "host": host,
        "port": port,
        "user": user,
        "password": password,
        "database": database,
    }


def get_gemini_api_key() -> str:
    key = os.environ.get("GEMINI_API_KEY")
    return key.strip() if key else ""


def has_gemini_key() -> bool:
    return bool(get_gemini_api_key())


def check_mysql_connection() -> tuple[bool, str]:
    cfg = get_mysql_config()
    conn = None
    try:
        conn = mysql.connector.connect(**cfg, connection_timeout=5)
        cursor = conn.cursor()
        cursor.execute("SELECT VERSION()")
        row = cursor.fetchone()
        version = row[0] if row else "unknown"
        cursor.close()
        return True, f"Connected to MySQL {version} database '{cfg['database']}'"
    except mysql.connector.Error as exc:
        code = exc.errno if exc.errno is not None else "unknown"
        return False, f"MySQL connection failed (error code: {code})"
    finally:
        if conn is not None and conn.is_connected():
            conn.close()


def check_configuration() -> dict:
    mysql_ok, mysql_msg = check_mysql_connection()
    cfg = get_mysql_config()
    return {
        "mysql_connected": mysql_ok,
        "mysql_database": cfg["database"],
        "mysql_message": mysql_msg,
        "gemini_configured": has_gemini_key(),
    }
