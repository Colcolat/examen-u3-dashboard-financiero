"""Pruebas propias del estudiante para validar invariantes adicionales."""

from __future__ import annotations

import json

from fastapi.testclient import TestClient

from app.store import store

from .conftest import graphql


ACCOUNTS = """
query {
  accounts { id name }
}
"""

SERIES = """
query Series($accountId: ID!, $fromDate: Date!, $toDate: Date!) {
  accountFinancialSeries(
    accountId: $accountId
    fromDate: $fromDate
    toDate: $toDate
  ) {
    openingBalance
    closingBalance
    points {
      date
      totalIncome
      totalExpense
      net
      balance
    }
  }
}
"""

CREATE = """
mutation Create($input: CreateTransactionInput!) {
  createTransaction(input: $input) {
    id
    accountId
    transactionDate
    transactionType
    amount
    idempotencyKey
  }
}
"""


def test_single_day_series_accumulates_same_day_movements_and_excludes_future_dates(
    client: TestClient,
) -> None:
    """Comprueba serie de un solo día con múltiples movimientos decimales, exclusión de fechas futuras y validación de rango."""
    created = graphql(
        client,
        "admin-empresa-a",
        CREATE,
        {
            "input": {
                "accountId": "account-a-bank",
                "transactionDate": "2026-11-02",
                "transactionType": "EXPENSE",
                "amount": "75.50",
                "idempotencyKey": "student-fin-001",
            }
        },
    )
    assert "errors" not in created

    payload = graphql(
        client,
        "admin-empresa-a",
        SERIES,
        {
            "accountId": "account-a-bank",
            "fromDate": "2026-11-02",
            "toDate": "2026-11-02",
        },
    )
    assert "errors" not in payload
    series = payload["data"]["accountFinancialSeries"]

    # Saldo base (1000.00) + 2026-10-31 (+200.00) + 2026-11-01 (+300.00) = 1500.00
    assert series["openingBalance"] == "1500.00"
    # Egresos del día: 100.00 + 75.50 = 175.50; movimientos posteriores (2026-11-04) e inactivos (2026-11-03) no participan
    assert series["closingBalance"] == "1324.50"
    assert series["points"] == [
        {
            "date": "2026-11-02",
            "totalIncome": "0.00",
            "totalExpense": "175.50",
            "net": "-175.50",
            "balance": "1324.50",
        }
    ]

    invalid_period = graphql(
        client,
        "admin-empresa-a",
        SERIES,
        {
            "accountId": "account-a-bank",
            "fromDate": "2026-11-07",
            "toDate": "2026-11-01",
        },
    )
    assert invalid_period["data"] is None
    assert invalid_period["errors"][0]["message"] == "El período no es válido"


def test_cross_company_mutation_and_unprivileged_session_are_rejected(
    client: TestClient,
) -> None:
    """Comprueba que las mutaciones respetan aislamiento multi-empresa y estado activo, y valida tokens sin permisos o inválidos."""
    initial_count = len(store.transactions)

    foreign_mutation = graphql(
        client,
        "admin-empresa-a",
        CREATE,
        {
            "input": {
                "accountId": "account-b-private",
                "transactionDate": "2026-11-05",
                "transactionType": "INCOME",
                "amount": "500.00",
                "idempotencyKey": "student-sec-foreign",
            }
        },
    )
    raw_foreign = json.dumps(foreign_mutation, ensure_ascii=False)
    assert foreign_mutation["data"] is None
    assert foreign_mutation["errors"][0]["message"] == "Cuenta no disponible"
    for secret in ("Cuenta privada", "5000.00", "company-b", "account-b-private"):
        assert secret not in raw_foreign

    inactive_mutation = graphql(
        client,
        "admin-empresa-a",
        CREATE,
        {
            "input": {
                "accountId": "account-a-closed",
                "transactionDate": "2026-11-05",
                "transactionType": "INCOME",
                "amount": "50.00",
                "idempotencyKey": "student-sec-closed",
            }
        },
    )
    assert inactive_mutation["data"] is None
    assert inactive_mutation["errors"][0]["message"] == "Cuenta no disponible"
    assert len(store.transactions) == initial_count

    no_permission = graphql(client, "sin-lectura-empresa-a", ACCOUNTS)
    assert no_permission["data"] is None
    assert no_permission["errors"][0]["message"] == "Permiso insuficiente"

    invalid_token = graphql(client, "token-inexistente", ACCOUNTS)
    assert invalid_token["data"] is None
    assert invalid_token["errors"][0]["message"] == "No autorizado"


def test_idempotency_normalizes_decimal_and_allows_equal_movements_with_distinct_keys(
    client: TestClient,
) -> None:
    """Comprueba equivalencia por Decimal/tipo normalizados en reintentos, creación legítima con llave distinta y conflicto por cuenta distinta."""
    first = graphql(
        client,
        "admin-empresa-a",
        CREATE,
        {
            "input": {
                "accountId": "account-a-bank",
                "transactionDate": "2026-11-06",
                "transactionType": "income",
                "amount": "40",
                "idempotencyKey": "student-idem-norm",
            }
        },
    )
    retry_formatted = graphql(
        client,
        "admin-empresa-a",
        CREATE,
        {
            "input": {
                "accountId": "account-a-bank",
                "transactionDate": "2026-11-06",
                "transactionType": "INCOME",
                "amount": "40.00",
                "idempotencyKey": "  student-idem-norm  ",
            }
        },
    )
    assert "errors" not in first
    assert "errors" not in retry_formatted
    first_id = first["data"]["createTransaction"]["id"]
    assert retry_formatted["data"]["createTransaction"]["id"] == first_id
    assert sum(tx.idempotency_key == "student-idem-norm" for tx in store.transactions) == 1

    # Mismos datos con llave distinta deben crear un segundo movimiento legítimo
    distinct_key = graphql(
        client,
        "admin-empresa-a",
        CREATE,
        {
            "input": {
                "accountId": "account-a-bank",
                "transactionDate": "2026-11-06",
                "transactionType": "INCOME",
                "amount": "40.00",
                "idempotencyKey": "student-idem-second",
            }
        },
    )
    assert "errors" not in distinct_key
    assert distinct_key["data"]["createTransaction"]["id"] != first_id

    # Reutilizar la primera llave cambiando solo la cuenta debe rechazarse con "otros datos"
    different_account = graphql(
        client,
        "admin-empresa-a",
        CREATE,
        {
            "input": {
                "accountId": "account-a-cash",
                "transactionDate": "2026-11-06",
                "transactionType": "INCOME",
                "amount": "40.00",
                "idempotencyKey": "student-idem-norm",
            }
        },
    )
    assert different_account["data"] is None
    assert "otros datos" in different_account["errors"][0]["message"].lower()
