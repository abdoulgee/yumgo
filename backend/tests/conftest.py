import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.main import app


@pytest.fixture(autouse=True)
def _reset_rate_limiter():
    """Each test starts with a clean rate-limit window."""
    from app.core.ratelimit import limiter

    limiter.reset()
    yield
    limiter.reset()


@pytest.fixture
def db_factory(tmp_path, monkeypatch):
    """A throwaway in-memory database plus a temporary upload directory."""
    monkeypatch.setattr("app.config.settings.upload_dir", str(tmp_path / "uploads"))

    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,  # keep one connection so the in-memory DB persists
    )
    Base.metadata.create_all(bind=engine)
    return sessionmaker(bind=engine, autoflush=False, autocommit=False)


@pytest.fixture
def client(db_factory):
    def override_get_db():
        db = db_factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    # The WebSocket and background sweeper open their own sessions, so point
    # SessionLocal at the test database too.
    import app.database as database_module
    import app.main as main_module
    import app.routers.ws as ws_module

    originals = (database_module.SessionLocal, main_module.SessionLocal, ws_module.SessionLocal)
    database_module.SessionLocal = db_factory
    main_module.SessionLocal = db_factory
    ws_module.SessionLocal = db_factory

    with TestClient(app) as test_client:
        yield test_client

    database_module.SessionLocal, main_module.SessionLocal, ws_module.SessionLocal = originals
    app.dependency_overrides.clear()


# --- Account helpers -------------------------------------------------------


def _register(client, username, email, password="escrow2026"):
    response = client.post(
        "/api/auth/register",
        json={"username": username, "email": email, "password": password},
    )
    assert response.status_code == 201, response.text
    return response.json()


@pytest.fixture
def registered(client):
    """Register a known account and return its payload plus credentials."""
    credentials = {
        "username": "Alice_01",
        "email": "Alice@Example.com",
        "password": "hunter2pass",
    }
    response = client.post("/api/auth/register", json=credentials)
    assert response.status_code == 201
    return {"credentials": credentials, **response.json()}


class Actor:
    """A registered user plus the auth header for their session."""

    def __init__(self, client, payload):
        self.client = client
        self.token = payload["access_token"]
        self.user = payload["user"]
        self.username = self.user["username"]
        self.id = self.user["id"]

    @property
    def headers(self):
        from app.config import settings

        headers = {"Authorization": f"Bearer {self.token}"}
        # The double-submit CSRF token: echo the cookie back in the header.
        csrf = self.client.cookies.get(settings.csrf_cookie_name)
        if csrf:
            headers[settings.csrf_header_name] = csrf
        return headers

    def get(self, url, **kwargs):
        return self.client.get(url, headers=self.headers, **kwargs)

    def post(self, url, **kwargs):
        return self.client.post(url, headers=self.headers, **kwargs)

    def put(self, url, **kwargs):
        return self.client.put(url, headers=self.headers, **kwargs)


@pytest.fixture
def buyer(client):
    return Actor(client, _register(client, "buyer_bea", "bea@example.com"))


@pytest.fixture
def seller(client):
    return Actor(client, _register(client, "seller_sam", "sam@example.com"))


@pytest.fixture
def outsider(client):
    return Actor(client, _register(client, "nosy_ned", "ned@example.com"))


# --- Escrow helpers --------------------------------------------------------


ESCROW_PAYLOAD = {
    "title": "Vintage synth, boxed",
    "description": "Roland Juno-106, serviced, with original case.",
    "amount": "0.07500000",
    "currency": "BTC",
    "expiration_days": 7,
}


@pytest.fixture
def escrow(buyer):
    """An escrow created by the buyer, still awaiting a seller."""
    response = buyer.post("/api/escrows", json=ESCROW_PAYLOAD)
    assert response.status_code == 201, response.text
    return response.json()


@pytest.fixture
def invite_token(escrow):
    return escrow["invite_url"].rsplit("/", 1)[-1]


@pytest.fixture
def joined_escrow(buyer, seller, escrow, invite_token):
    """An escrow the seller has accepted — status Waiting Funding."""
    response = seller.post(f"/api/invites/{invite_token}/accept")
    assert response.status_code == 200, response.text
    return response.json()


@pytest.fixture
def staff(client, db_factory):
    """A signed-in staff member."""
    payload = _register(client, "ops_olive", "olive@example.com")
    db = db_factory()
    from app.models import User

    user = db.get(User, payload["user"]["id"])
    user.is_staff = True
    db.commit()
    db.close()

    actor = Actor(client, payload)
    actor.user["is_staff"] = True
    return actor


@pytest.fixture
def admin_actor(client, db_factory, monkeypatch):
    """The platform's Escrow Admin, seated in every escrow."""
    from app.services import escrows as escrow_service

    monkeypatch.setattr("app.config.settings.escrow_admin_password", "admin-test-pw")
    db = db_factory()
    escrow_service.ensure_admin_user(db)
    db.close()

    payload = client.post(
        "/api/auth/login", json={"identifier": "escrow_admin", "password": "admin-test-pw"}
    ).json()
    return Actor(client, payload)


@pytest.fixture
def wallets(client, staff):
    """Active receiving addresses, so payments can actually be declared."""
    for currency, address in (
        ("BTC", "bc1qplaceholderbtcaddressfortests00000000"),
        ("ETH", "0xPlaceholderEthAddressForTests000000000000"),
        ("USDC", "0xPlaceholderUsdcAddressForTests00000000000"),
        ("USDT_TRC20", "TPlaceholderTronAddressForTests0000000"),
        ("USDT_ERC20", "0xPlaceholderUsdtErcAddressForTests0000000"),
    ):
        response = staff.put(
            f"/api/admin/wallets/{currency}",
            json={
                "address": address,
                "memo": "",
                "network": "",
                "instructions": "Send only on the stated network.",
                "is_active": True,
            },
        )
        assert response.status_code == 200, response.text
    return True


@pytest.fixture
def awaiting_escrow(buyer, joined_escrow, wallets):
    """Buyer has declared the full payment — status Awaiting Confirmation."""
    response = buyer.post(
        f"/api/escrows/{joined_escrow['id']}/actions/declare_payment",
        json={"note": "", "tx_hash": "abc123def456"},
    )
    assert response.status_code == 200, response.text
    return response.json()


@pytest.fixture
def active_escrow(staff, awaiting_escrow):
    """Admin has confirmed the deposit — status Escrow Active."""
    deposit = next(
        tx for tx in awaiting_escrow["transactions"] if tx["kind"] == "DEPOSIT"
    )
    response = staff.post(
        f"/api/admin/transactions/{deposit['id']}/confirm",
        json={"note": "Verified on-chain.", "tx_hash": "abc123def456", "address": ""},
    )
    assert response.status_code == 200, response.text
    return awaiting_escrow


PNG_BYTES = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x06\x00\x00\x00\x1f\x15\xc4\x89\x00\x00\x00\nIDATx\x9cc\x00\x01"
    b"\x00\x00\x05\x00\x01\r\n-\xb4\x00\x00\x00\x00IEND\xaeB`\x82"
)
