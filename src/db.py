"""MySQL 연결. 접속 정보는 .env에서 읽는다."""
import os
import sys

import mysql.connector
from dotenv import load_dotenv

# 원본과 오류를 심은 복사본이 섞이지 않도록 데이터베이스를 나눈다.
DATABASES = {"raw": "finops", "planted": "finops_planted", "official": "finops_official",
             "months": "finops_months"}


def connect(name="raw", create=False):
    load_dotenv()
    if not os.getenv("DB_PASSWORD"):
        sys.exit(".env 파일의 DB_PASSWORD= 뒤에 MySQL 비밀번호를 입력하고 저장한 뒤 다시 실행하세요.")
    conn = mysql.connector.connect(
        host=os.getenv("DB_HOST", "localhost"),
        port=int(os.getenv("DB_PORT", "3306")),
        user=os.getenv("DB_USER", "root"),
        password=os.getenv("DB_PASSWORD"),
    )
    if create:
        conn.cursor().execute(f"CREATE DATABASE IF NOT EXISTS {DATABASES[name]} CHARACTER SET utf8mb4")
    conn.database = DATABASES[name]
    return conn
