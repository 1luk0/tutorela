"""Base declarativa, motor MySQL y Unit of Work."""

from collections.abc import Iterator
from datetime import UTC, datetime
from types import TracebackType

from sqlalchemy import BigInteger, DateTime, Integer, MetaData, SmallInteger, create_engine
from sqlalchemy.dialects import mysql
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker

NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}

MYSQL_TABLE_ARGS = {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4",
                    "mysql_collate": "utf8mb4_0900_ai_ci"}


# Tipos de identificador y enteros sin signo en MySQL (data-model.md: BIGINT UNSIGNED).
# SQLite solo autoincrementa INTEGER PRIMARY KEY (pruebas); MySQL usa BIGINT UNSIGNED.
IdType = (BigInteger().with_variant(mysql.BIGINT(unsigned=True), "mysql")
          .with_variant(Integer, "sqlite"))
UIntType = Integer().with_variant(mysql.INTEGER(unsigned=True), "mysql")
USmallIntType = SmallInteger().with_variant(mysql.SMALLINT(unsigned=True), "mysql")
DateTime6 = DateTime().with_variant(mysql.DATETIME(fsp=6), "mysql")


def utcnow() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime6, default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime6, default=utcnow, onupdate=utcnow,
                                                 nullable=False)


def make_engine(url: str) -> Engine:
    return create_engine(url, pool_pre_ping=True, pool_recycle=3600, future=True)


class Database:
    """Agrupa el motor y la fábrica de sesiones."""

    def __init__(self, url: str) -> None:
        self.engine = make_engine(url)
        self.session_factory = sessionmaker(bind=self.engine, expire_on_commit=False,
                                            autoflush=True)

    def new_session(self) -> Session:
        return self.session_factory()


class UnitOfWork:
    """Una transacción por caso de uso: commit al terminar, rollback ante error."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def __enter__(self) -> "UnitOfWork":
        return self

    def __exit__(self, exc_type: type[BaseException] | None, exc: BaseException | None,
                 tb: TracebackType | None) -> None:
        if exc_type is None:
            self.session.commit()
        else:
            self.session.rollback()

    def flush(self) -> None:
        self.session.flush()


def session_scope(db: Database) -> Iterator[Session]:
    session = db.new_session()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
