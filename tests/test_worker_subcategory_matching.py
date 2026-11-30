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

def _full_day_matching_connection():
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute("""
        CREATE TABLE workers (
            id INTEGER PRIMARY KEY,
            worker_id TEXT,
            fullname TEXT,
            skills TEXT,
            latitude REAL,
            longitude REAL,
            status TEXT,
            is_deleted INTEGER,
            is_available INTEGER,
            is_online INTEGER,
            work_type TEXT,
            service_radius_km REAL
        )
    """)
    conn.execute("""
        CREATE TABLE worker_service_preferences (
            worker_id INTEGER NOT NULL,
            service_id INTEGER NOT NULL,
            PRIMARY KEY(worker_id, service_id)
        )
    """)
    conn.executemany("""
        INSERT INTO workers (
            id, worker_id, fullname, skills, latitude, longitude,
            status, is_deleted, is_available, is_online, work_type,
            service_radius_km
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, [
        # An offline Full-Day worker with the exact selected subcategory.
        (1, "SV10001", "Exact Match", "Cleaning", 28.0, 79.0,
         "Active", 0, 1, 0, "full-day", 30),
        # Same category, but the worker selected a different subcategory.
        (2, "SV10002", "Wrong Subcategory", "Cleaning", 28.0, 79.0,
         "Active", 0, 1, 1, "full-day", 30),
        # Exact service preference, but the worker's main category differs.
        (3, "SV10003", "Wrong Category", "Plumbing", 28.0, 79.0,
         "Active", 0, 1, 1, "full-day", 30),
    ])
    conn.executemany("""
        INSERT INTO worker_service_preferences(worker_id, service_id)
        VALUES (?, ?)
    """, [(1, 101), (2, 102), (3, 101)])
    return conn


def test_full_day_matching_requires_exact_selected_subcategory_and_preserves_mode_rules(monkeypatch):
    import routes.customer as customer_routes

    monkeypatch.setattr(
        customer_routes,
        "_worker_has_schedule_conflict",
        lambda *args, **kwargs: False,
    )
    conn = _full_day_matching_connection()
    try:
        candidate = customer_routes.find_nearest_worker(
            conn, "Cleaning", 28.0, 79.0,
            mode="full-day", service_id=101,
            preferred_date="2026-12-01", preferred_time="09:00",
        )

        assert candidate is not None
        assert candidate["worker_db_id"] == 1
        # Full-Day continues to allow offline workers and retain its 30 km cap.
        assert candidate["service_radius_km"] == 30.0

        assert customer_routes.count_eligible_workers(
            conn, "Cleaning", 28.0, 79.0,
            mode="full-day", service_id=101,
            preferred_date="2026-12-01", preferred_time="09:00",
        ) == 1
    finally:
        conn.close()


def test_full_day_matching_fails_closed_without_a_subcategory_id(monkeypatch):
    import routes.customer as customer_routes

    monkeypatch.setattr(
        customer_routes,
        "_worker_has_schedule_conflict",
        lambda *args, **kwargs: False,
    )
    conn = _full_day_matching_connection()
    try:
        assert customer_routes.find_nearest_worker(
            conn, "Cleaning", 28.0, 79.0,
            mode="full-day",
        ) is None
        assert customer_routes.count_eligible_workers(
            conn, "Cleaning", 28.0, 79.0,
            mode="full-day",
        ) == 0
        assert customer_routes._worker_matches_service(conn, 1, None) is False
    finally:
        conn.close()


def test_full_day_checkout_requires_the_customer_selected_subcategory():
    root = Path(__file__).resolve().parents[1]
    source = (root / "routes/customer.py").read_text(encoding="utf-8")
    tree = ast.parse(source)

    functions = {
        node.name: node
        for node in ast.walk(tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    }
    for function_name in ("service_details", "payment"):
        literals = {
            node.value
            for node in ast.walk(functions[function_name])
            if isinstance(node, ast.Constant) and isinstance(node.value, str)
        }
        assert "Choose a Full-Day subcategory first." in literals

    assert '"service_id": safe_int(session.get("selected_service_id"), 0) or None' in source

def test_worker_subcategory_filter_script_does_not_read_removed_skills_field():
    root = Path(__file__).resolve().parents[1]
    template = (root / "templates/worker/edit_profile.html").read_text(encoding="utf-8")

    # The old hidden multi-skill field no longer exists. Reading its dataset
    # threw before syncSubcategories() could filter options for the selected Skill.
    assert 'document.getElementById("skills").dataset.saved' not in template
    assert 'skillCategorySelect.addEventListener("change", syncSubcategories)' in template
    assert "syncSubcategories();" in template
    assert '.subcategory-option[hidden] { display: none !important; }' in template
    assert 'id="subcategoryPicker"' in template
    assert 'id="subcategoryTrigger"' in template
    assert 'id="subcategoryPanel"' in template
    assert 'id="subcategorySummary"' in template
    assert 'id="subcategoryEmpty"' in template
    assert 'aria-expanded="false"' in template
    assert 'subcategoryPicker.classList.contains("open")' in template
    assert 'subcategoryEmpty.hidden = availableCount > 0' in template
    assert 'subcategoryTrigger.disabled = selectedCategory === ""' in template
    assert 'Subcategories selected' in template
    assert 'name="subcategories"' in template



def test_worker_subcategory_payout_preview_matches_commission_settlement_rules():
    from routes.worker import _calculate_worker_subcategory_payout

    # External Partner: both Partner and Sivdhi commission are deducted.
    assert _calculate_worker_subcategory_payout(500, 10, 10, "external") == 400.0
    # Sivdhi Direct retains both shares as company income; worker share is unchanged.
    assert _calculate_worker_subcategory_payout(500, 10, 10, "internal") == 400.0
    # A worker with no Partner attribution does not lose a Partner commission.
    assert _calculate_worker_subcategory_payout(500, 10, 10, "none") == 450.0
    # Full precision is rounded consistently to the finance ledger's currency precision.
    assert _calculate_worker_subcategory_payout(199.99, 10, 10, "external") == 159.99


def test_worker_edit_profile_dropdown_displays_normal_and_full_day_worker_payouts():
    root = Path(__file__).resolve().parents[1]
    template = (root / "templates/worker/edit_profile.html").read_text(encoding="utf-8")
    route = (root / "routes/worker.py").read_text(encoding="utf-8")

    assert "normal_worker_payout" in route
    assert "full_day_worker_payout" in route
    assert "Worker gets ₹" in template
    assert "Full-Day:" in template
    assert "partner_commission_percent" in route
    assert "platform_commission_percent" in route
