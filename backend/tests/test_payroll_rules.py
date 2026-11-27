"""Short days cost casual leave first and salary only when none is left. No database needed."""
import asyncio

from app.services import attendance, payroll


def fake(rows_for, calls, updated=1):
    async def run(sql, args=(), **kw):
        calls.append((sql, args))
        if sql.startswith("UPDATE"):
            return updated
        for fragment, rows in rows_for.items():
            if fragment in sql:
                return rows
        return [] if kw.get("fetch_all") else None
    return run


def test_month_deductions(monkeypatch):
    calls = []
    monkeypatch.setattr(payroll, "execute_query", fake({"leave_deductions": [{"amount": 0.5}], "leave_requests": [{"days": 1}]}, calls))
    lines, total = asyncio.run(payroll.month_deductions(1, 22000, 10, 2026))
    assert [l["amount"] for l in lines] == [500, 1000] and total == 1500      # half a day, not a quarter
    assert any("type = 'short_day_salary'" in sql for sql, _ in calls)


def test_short_days_take_leave_before_salary(monkeypatch):
    for updated, kind in ((1, "half_day_short_work"), (0, "short_day_salary")):
        calls = []
        monkeypatch.setattr(attendance, "execute_query", fake({"COUNT(*)": {"cnt": 3}}, calls, updated))
        function = attendance.check_and_deduct_half_day_leave
        asyncio.run(function(1))
        assert [a[1] for sql, a in calls if sql.startswith("INSERT")] == [kind]
