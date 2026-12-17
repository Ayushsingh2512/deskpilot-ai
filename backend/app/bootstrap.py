import asyncio
from datetime import date
from uuid import UUID

from psycopg import AsyncConnection, sql
from sqlalchemy.engine import make_url

from backend.app.config import settings

EMPLOYEES = [
    ("Mira Voss", "HR", "People Operations Lead"),
    ("Avery Rao", "ENG", "Software Engineer"),
    ("Dina Bell", "IT", "IT Operations Lead"),
    ("Jules Nair", "ENG", "Engineering Lead"),
    ("Sol Mehta", "FIN", "Finance Lead"),
    ("Ari Park", "HR", "Recruiting Partner"),
    ("Nila Bose", "IT", "Support Analyst"),
    ("Tarin Shah", "ENG", "QA Engineer"),
    ("Imani Vale", "FIN", "Finance Analyst"),
    ("Dev Cole", "ENG", "Product Designer"),
    ("Cass Iyer", "IT", "Systems Analyst"),
    ("Sam Dutt", "HR", "People Coordinator"),
    ("Reva Lin", "ENG", "Backend Engineer"),
    ("Leo Roy", "FIN", "Payroll Analyst"),
    ("Zia Paul", "IT", "Service Desk Analyst"),
    ("Noa Sen", "ENG", "Data Engineer"),
    ("Kai Das", "HR", "Learning Specialist"),
    ("Uma Beck", "FIN", "Travel Coordinator"),
    ("Uma Nair", "IT", "Endpoint Engineer"),
    ("Rin Ora", "ENG", "Frontend Engineer"),
]
DEPARTMENTS = {
    "HR": "People Operations",
    "IT": "Technology Services",
    "ENG": "Engineering",
    "FIN": "Finance",
}
LEADS = {"HR": "E101", "IT": "E103", "ENG": "E104", "FIN": "E105"}


async def bootstrap() -> None:
    config = settings()
    url = make_url(config.admin_database_url).set(drivername="postgresql")
    async with await AsyncConnection.connect(url.render_as_string(hide_password=False)) as conn:
        await conn.execute("SELECT pg_advisory_xact_lock(412502)")
        for role, secret in (
            ("desk_policy", config.policy_db_password),
            ("desk_reader", config.reader_db_password),
            ("desk_writer", config.writer_db_password),
        ):
            identifier = sql.Identifier(role)
            found = await conn.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (role,))
            if not await found.fetchone():
                await conn.execute(sql.SQL("CREATE ROLE {} LOGIN").format(identifier))
            await conn.execute(
                sql.SQL("ALTER ROLE {} PASSWORD {}").format(
                    identifier, sql.Literal(secret.get_secret_value())
                )
            )
        grants = (
            "REVOKE CREATE ON SCHEMA public FROM PUBLIC",
            "GRANT USAGE ON SCHEMA public TO desk_policy, desk_reader, desk_writer",
            "GRANT SELECT ON policy_documents, policy_chunks TO desk_policy",
            "GRANT SELECT ON departments, leave_balances, leave_requests, assigned_assets TO desk_reader",
            "GRANT SELECT (id, department_id, manager_id, designation) ON employees TO desk_reader",
            "GRANT SELECT ON tickets TO desk_reader",
            "GRANT SELECT (number, employee_id, request_id) ON tickets TO desk_writer",
            "GRANT INSERT (employee_id, request_id, category, title, description) ON tickets TO desk_writer",
            "GRANT USAGE ON SEQUENCE tickets_number_seq TO desk_writer",
        )
        for grant in grants:
            await conn.execute(grant)

        for key, name in DEPARTMENTS.items():
            await conn.execute(
                "INSERT INTO departments VALUES (%s, %s) ON CONFLICT DO NOTHING", (key, name)
            )
        for number, (name, department, job) in enumerate(EMPLOYEES, 101):
            employee_id = f"E{number}"
            await conn.execute(
                """INSERT INTO employees (id, full_name, department_id, designation, email,
                   phone, joining_date, location, status)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s,'active') ON CONFLICT DO NOTHING""",
                (
                    employee_id,
                    name,
                    department,
                    job,
                    f"{employee_id.lower()}@novatech.example",
                    f"+1-202-555-{number:04}",
                    date(2022 + number % 3, number % 12 + 1, 8),
                    ("Bengaluru", "Pune", "Remote")[number % 3],
                ),
            )
        for number, (_, department, _) in enumerate(EMPLOYEES, 101):
            employee_id = f"E{number}"
            lead = LEADS[department]
            await conn.execute(
                "UPDATE employees SET manager_id=%s WHERE id=%s AND manager_id IS NULL",
                (lead if lead != employee_id else None, employee_id),
            )
            for kind, entitlement, used in (
                ("annual", 20, 12 if number == 102 else number % 14),
                ("sick", 10, number % 5),
            ):
                await conn.execute(
                    """INSERT INTO leave_balances (employee_id, leave_type, entitlement, used)
                       VALUES (%s,%s,%s,%s) ON CONFLICT DO NOTHING""",
                    (employee_id, kind, entitlement, used),
                )
            await conn.execute(
                "INSERT INTO leave_requests VALUES (%s,%s,'annual',%s,%s,'approved') ON CONFLICT DO NOTHING",
                (f"LR-{number}", employee_id, date(2026, 7, 6), date(2026, 7, 8)),
            )
            await conn.execute(
                "INSERT INTO assigned_assets VALUES (%s,%s,'Laptop',%s,%s) ON CONFLICT DO NOTHING",
                (
                    f"NT-{number}",
                    employee_id,
                    "ThinkPad T14 Gen 4" if number % 2 == 0 else "Dell Latitude 5440",
                    date(2024, 9, 2),
                ),
            )
        await conn.execute(
            """INSERT INTO tickets (employee_id, request_id, category, title, description, status)
               SELECT 'E102', %s, 'Account', 'MFA enrollment', 'Demo enrollment request', 'closed'
               WHERE NOT EXISTS (SELECT 1 FROM tickets WHERE employee_id='E102' AND request_id=%s)
               ON CONFLICT DO NOTHING""",
            (UUID(int=1), UUID(int=1)),
        )


if __name__ == "__main__":
    asyncio.run(bootstrap(), loop_factory=asyncio.SelectorEventLoop)
