import ast
import sqlite3
from pathlib import Path


def test_worker_service_preference_requires_exact_subcategory():
    from routes.customer import _worker_matches_service

    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute("""
        CREATE TABLE worker_service_preferences (
            worker_id INTEGER NOT NULL,
            service_id INTEGER NOT NULL,
            PRIMARY KEY(worker_id, service_id)
        )
    """)
    conn.execute(
        "INSERT INTO worker_service_preferences(worker_id, service_id) VALUES (?, ?)",
        (7, 101),
    )

    assert _worker_matches_service(conn, 7, 101) is True
    assert _worker_matches_service(conn, 7, 102) is False
    assert _worker_matches_service(conn, 8, 101) is False
    conn.close()


def test_worker_profile_offers_one_skill_and_multiple_subcategories():
    root = Path(__file__).resolve().parents[1]
    template = (root / "templates/worker/edit_profile.html").read_text(encoding="utf-8")

    assert 'name="skill_category"' in template
    assert 'name="subcategories"' in template
    assert "Choose one Skill" in template
    assert 'name="skills" multiple' not in template


def test_assignment_monitor_passes_booking_subcategory_to_worker_matching():
    root = Path(__file__).resolve().parents[1]
    source = (root / "utils/assignment_monitor.py").read_text(encoding="utf-8")

    assert source.count('service_id=(booking["service_id"] if "service_id" in booking.keys() else None)') >= 3


def test_partner_home_does_not_show_worker_id_reminder_banner():
    root = Path(__file__).resolve().parents[1]
    template = (root / "templates/partner/home.html").read_text(encoding="utf-8")

    assert "worker-id-policy-banner" not in template
    assert "Worker ID Card Rule:" not in template


def test_public_organization_schema_contains_sivdhi_social_profiles():
    root = Path(__file__).resolve().parents[1]
    template = (root / "templates/customer/home.html").read_text(encoding="utf-8")

    assert '"@type": "Organization"' in template
    assert "https://www.instagram.com/sivdhiapp/" in template
    assert "https://www.facebook.com/share/1ALe4RqBKM/" in template
    assert "https://www.threads.com/@sivdhiapp" in template


def test_worker_dashboard_counts_public_worker_id_booking_rows():
    root = Path(__file__).resolve().parents[1]
    source = (root / "routes/worker.py").read_text(encoding="utf-8")

    assert "OR CAST(worker_id AS TEXT) = ?" in source
    assert "booking_params = (worker_db_id, worker_db_id, worker_db_id, worker_id)" in source


def test_customer_payment_passes_selected_subcategory_to_all_worker_checks():
    root = Path(__file__).resolve().parents[1]
    source = (root / "routes/customer.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    payment = next(
        node for node in ast.walk(tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and node.name == "payment"
    )
    calls = [
        node for node in ast.walk(payment)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "find_nearest_worker"
    ]

    assert len(calls) == 3
    for call in calls:
        service_id = next(
            (keyword.value for keyword in call.keywords if keyword.arg == "service_id"),
            None,
        )
        assert service_id is not None
        expression = ast.unparse(service_id)
        assert "safe_int" in expression
        assert "selected_service_id" in expression
