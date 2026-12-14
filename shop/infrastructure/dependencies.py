import os

import boto3
from dotenv import load_dotenv
from sqlalchemy import create_engine, event
from sqlalchemy.engine import URL, Engine
from sqlalchemy.orm import sessionmaker

from shop.infrastructure.database import UnitOfWork

load_dotenv()

USE_IAM_AUTH = os.getenv("DB_IAM_AUTH", "false").lower() == "true"

AWS_REGION = os.getenv("AWS_REGION", "eu-north-1")


def create_database_engine() -> Engine:
    if not USE_IAM_AUTH:
        database_url = os.environ["DATABASE_URL"]

        return create_engine(
            database_url,
            pool_pre_ping=True,
        )

    db_host = os.environ["DB_HOST"]
    db_port = int(os.getenv("DB_PORT", "5432"))
    db_name = os.environ["DB_NAME"]
    db_user = os.environ["DB_USER"]

    database_url = URL.create(
        drivername="postgresql+psycopg",
        username=db_user,
        host=db_host,
        port=db_port,
        database=db_name,
        query={
            "sslmode": "require",
            "connect_timeout": "10",
        },
    )

    engine = create_engine(
        database_url,
        pool_size=1,
        max_overflow=0,
        pool_pre_ping=True,
    )

    rds_client = boto3.client(
        "rds",
        region_name=AWS_REGION,
    )

    @event.listens_for(engine, "do_connect")
    def provide_iam_token(
        dialect,
        conn_rec,
        cargs,
        cparams,
    ) -> None:
        token = rds_client.generate_db_auth_token(
            DBHostname=db_host,
            Port=db_port,
            DBUsername=db_user,
            Region=AWS_REGION,
        )

        cparams["password"] = token

    return engine


engine = create_database_engine()

SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    expire_on_commit=False,
)


def get_uow() -> UnitOfWork:
    return UnitOfWork(SessionLocal)
