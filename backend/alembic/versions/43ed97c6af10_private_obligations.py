"""Enforce private commitment ownership and company membership on runtime SQL."""

from alembic import op

revision = "43ed97c6af10"
down_revision = "2b8f01ace394"
branch_labels = None
depends_on = None

_TABLES = ("obligation_plans", "obligation_settlements", "obligation_settlement_reversals")


def upgrade() -> None:
    actor = "NULLIF(current_setting('s4p.user_id', true), '')::uuid"
    plan = f"""owner_user_id = {actor} AND EXISTS (
        SELECT 1 FROM user_roles ur
        JOIN role_permissions rp ON rp.role_id = ur.role_id
        JOIN permissions p ON p.id = rp.permission_id
        WHERE ur.user_id = {actor} AND p.resource = 'core.company' AND p.action = 'read'
        AND (rp.company_scope = 'ANY' OR EXISTS (
            SELECT 1 FROM user_company_access a
            WHERE a.user_id = ur.user_id AND a.company_id = obligation_plans.company_id)))"""
    # Parent tables have their own policies, so this also checks the company.
    settlement = "EXISTS (SELECT 1 FROM obligation_plans p WHERE p.id = obligation_settlements.plan_id)"
    reversal = """EXISTS (SELECT 1 FROM obligation_settlements s
        WHERE s.id = obligation_settlement_reversals.settlement_id)"""
    for table, predicate, writer in zip(_TABLES, (plan, settlement, reversal),
                                        (plan, f"({settlement}) AND created_by_user_id = {actor}",
                                         f"({reversal}) AND reversed_by_user_id = {actor}"), strict=True):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"CREATE POLICY private_read ON {table} FOR SELECT USING ({predicate})")
        op.execute(f"CREATE POLICY private_insert ON {table} FOR INSERT WITH CHECK ({writer})")
    op.execute(f"CREATE POLICY private_update ON obligation_plans FOR UPDATE USING ({plan}) WITH CHECK ({plan})")


def downgrade() -> None:
    op.execute("DROP POLICY private_update ON obligation_plans")
    for table in reversed(_TABLES):
        op.execute(f"DROP POLICY private_insert ON {table}")
        op.execute(f"DROP POLICY private_read ON {table}")
        op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY")
