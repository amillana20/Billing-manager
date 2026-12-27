import os
import psycopg2
import psycopg2.extras
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

# En local usa SQLite, en producción usa PostgreSQL
DATABASE_URL = os.environ.get("DATABASE_URL")


def _get_conn():
    conn = psycopg2.connect(DATABASE_URL)
    return conn


def crear_tablas() -> None:
    with _get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                CREATE TABLE IF NOT EXISTS gastos (
                    id          SERIAL PRIMARY KEY,
                    descripcion TEXT   NOT NULL,
                    importe     REAL   NOT NULL CHECK(importe > 0),
                    categoria   TEXT   NOT NULL,
                    fecha       TEXT   NOT NULL
                )
            """)
            cur.execute("""
                CREATE TABLE IF NOT EXISTS presupuestos (
                    mes     TEXT PRIMARY KEY,
                    importe REAL NOT NULL CHECK(importe > 0)
                )
            """)
            cur.execute("""
                CREATE TABLE IF NOT EXISTS gastos_fijos (
                    id          SERIAL PRIMARY KEY,
                    descripcion TEXT   NOT NULL,
                    importe     REAL   NOT NULL CHECK(importe > 0),
                    categoria   TEXT   NOT NULL
                )
            """)
            # Activa Row-Level Security para que la API pública de Supabase
            # (clave anon) no pueda leer ni modificar las tablas. El backend
            # se conecta como propietario de las tablas y no se ve afectado.
            for tabla in ("gastos", "presupuestos", "gastos_fijos"):
                cur.execute(f"ALTER TABLE {tabla} ENABLE ROW LEVEL SECURITY")
        conn.commit()


def añadir_gasto(
    descripcion: str,
    importe: float,
    categoria: str,
    fecha: date | None = None,
) -> int:
    fecha_str = (fecha or date.today()).isoformat()
    with _get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO gastos (descripcion, importe, categoria, fecha)
                VALUES (%s, %s, %s, %s) RETURNING id
                """,
                (descripcion, importe, categoria, fecha_str),
            )
            id = cur.fetchone()[0]
        conn.commit()
        return id


def obtener_gastos(
    categoria: str | None = None,
    mes: str | None = None,
) -> list[dict]:
    query = "SELECT * FROM gastos WHERE 1=1"
    params = []

    if categoria:
        query += " AND categoria = %s"
        params.append(categoria)

    if mes:
        query += " AND SUBSTRING(fecha, 1, 7) = %s"
        params.append(mes)

    query += " ORDER BY fecha DESC, id DESC"

    with _get_conn() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(query, params)
            return [dict(r) for r in cur.fetchall()]


def obtener_gasto(id: int) -> dict | None:
    with _get_conn() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute("SELECT * FROM gastos WHERE id = %s", (id,))
            fila = cur.fetchone()
            return dict(fila) if fila else None


def editar_gasto(
    id: int,
    descripcion: str,
    importe: float,
    categoria: str,
    fecha: date,
) -> bool:
    with _get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE gastos
                SET descripcion = %s,
                    importe     = %s,
                    categoria   = %s,
                    fecha       = %s
                WHERE id = %s
                """,
                (descripcion, importe, categoria, fecha.isoformat(), id),
            )
            affected = cur.rowcount
        conn.commit()
        return affected > 0


def eliminar_gasto(id: int) -> bool:
    with _get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM gastos WHERE id = %s", (id,))
            affected = cur.rowcount
        conn.commit()
        return affected > 0


def totales_por_categoria(mes: str | None = None) -> list[dict]:
    query = "SELECT categoria, SUM(importe) as total FROM gastos"
    params = []

    if mes:
        query += " WHERE SUBSTRING(fecha, 1, 7) = %s"
        params.append(mes)

    query += " GROUP BY categoria ORDER BY total DESC"

    with _get_conn() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(query, params)
            return [dict(r) for r in cur.fetchall()]


def obtener_presupuesto(mes: str) -> float | None:
    with _get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT importe FROM presupuestos WHERE mes = %s", (mes,)
            )
            fila = cur.fetchone()
            return fila[0] if fila else None


def guardar_presupuesto(mes: str, importe: float) -> None:
    with _get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO presupuestos (mes, importe)
                VALUES (%s, %s)
                ON CONFLICT (mes) DO UPDATE SET importe = EXCLUDED.importe
                """,
                (mes, importe)
            )
        conn.commit()


# ── Gastos fijos ───────────────────────────────────────────────────────────────

def obtener_gastos_fijos() -> list[dict]:
    with _get_conn() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute("SELECT * FROM gastos_fijos ORDER BY id")
            return [dict(r) for r in cur.fetchall()]


def obtener_gasto_fijo(id: int) -> dict | None:
    with _get_conn() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute("SELECT * FROM gastos_fijos WHERE id = %s", (id,))
            fila = cur.fetchone()
            return dict(fila) if fila else None


def añadir_gasto_fijo(
    descripcion: str,
    importe: float,
    categoria: str,
) -> int:
    with _get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO gastos_fijos (descripcion, importe, categoria)
                VALUES (%s, %s, %s) RETURNING id
                """,
                (descripcion, importe, categoria),
            )
            id = cur.fetchone()[0]
        conn.commit()
        return id


def editar_gasto_fijo(
    id: int,
    descripcion: str,
    importe: float,
    categoria: str,
) -> bool:
    with _get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE gastos_fijos
                SET descripcion = %s,
                    importe     = %s,
                    categoria   = %s
                WHERE id = %s
                """,
                (descripcion, importe, categoria, id),
            )
            affected = cur.rowcount
        conn.commit()
        return affected > 0


def eliminar_gasto_fijo(id: int) -> bool:
    with _get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM gastos_fijos WHERE id = %s", (id,))
            affected = cur.rowcount
        conn.commit()
        return affected > 0


def empezar_mes(mes: str) -> tuple[int, int]:
    """
    Inserta los gastos fijos como gastos reales del mes indicado.
    La fecha de cada gasto es el día 1 del mes.

    Es idempotente: si un gasto fijo ya está en ese mes (misma descripción,
    importe y categoría con fecha día 1), no se vuelve a insertar. Así,
    pulsar "Empezar mes" dos veces no duplica nada, y si se añade un gasto
    fijo nuevo a mitad de mes, al volver a pulsar solo se inserta ese.

    Devuelve (insertados, omitidos).
    """
    fijos = obtener_gastos_fijos()
    fecha_str = date.fromisoformat(f"{mes}-01").isoformat()
    insertados = 0
    with _get_conn() as conn:
        with conn.cursor() as cur:
            for g in fijos:
                cur.execute(
                    """
                    INSERT INTO gastos (descripcion, importe, categoria, fecha)
                    SELECT %s, %s, %s, %s
                    WHERE NOT EXISTS (
                        SELECT 1 FROM gastos
                        WHERE descripcion = %s
                          AND importe     = %s::real
                          AND categoria   = %s
                          AND fecha       = %s
                    )
                    """,
                    (g["descripcion"], g["importe"], g["categoria"], fecha_str,
                     g["descripcion"], g["importe"], g["categoria"], fecha_str),
                )
                insertados += cur.rowcount
        conn.commit()
    return insertados, len(fijos) - insertados


# ── Actividad para Supabase ────────────────────────────────────────────────────

HORA_ACTIVIDAD = 4  # hora de España
ZONA_HORARIA = ZoneInfo("Europe/Madrid")
_ultima_actividad: date | None = None


def _ahora() -> datetime:
    return datetime.now(ZONA_HORARIA)


def _dia_actividad() -> date:
    """Día en curso, contando que cada día empieza a las HORA_ACTIVIDAD."""
    # Sin zona horaria para restar horas de reloj (cambios de hora incluidos)
    ahora = _ahora().replace(tzinfo=None)
    return (ahora - timedelta(hours=HORA_ACTIVIDAD)).date()


def comprobar_conexion() -> None:
    """Comprueba que la base de datos responde y mantiene activa la BD de
    Supabase. La usa el endpoint /health.

    Un simple "SELECT 1" no bastó para evitar el aviso de pausa de Supabase,
    así que se lee una tabla real y, una vez al día, en la primera visita a
    partir de las 4:00 (y también tras arrancar), se añade un gasto de prueba
    y se borra. Ambas cosas van en la misma transacción: el gasto nunca es
    visible en la app y, si algo falla a medias, no queda guardado.
    """
    global _ultima_actividad
    conn = _get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT id FROM gastos LIMIT 1")
            cur.fetchone()

            dia = _dia_actividad()
            toca = _ultima_actividad != dia
            if toca:
                cur.execute(
                    """
                    INSERT INTO gastos (descripcion, importe, categoria, fecha)
                    VALUES (%s, %s, %s, %s) RETURNING id
                    """,
                    ("[keep-alive]", 0.01, "Otros", date.today().isoformat()),
                )
                cur.execute(
                    "DELETE FROM gastos WHERE id = %s", (cur.fetchone()[0],)
                )
        conn.commit()
        if toca:
            _ultima_actividad = dia
    finally:
        conn.close()
