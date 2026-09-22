"""unique group names

Revision ID: 0002
Revises: 0001
Create Date: 2026-09-22 10:09:17.341929

Adds a case-insensitive unique index on groups.name, matching the app-level check
added to the create-group route in the same change.

Safety: if any existing groups already share a name (case-insensitively), creating
the index would fail with an opaque Postgres error, or - if run some other way -
could invite a "just dedupe them" script that quietly deletes or renames someone's
data. Neither is acceptable for real club data, so upgrade() checks for duplicates
first and, if it finds any, raises with the exact rows involved and stops without
touching anything. Resolve them by hand (rename one, or merge/delete groups the way
this ever migrates, given the fan-out into book_picks and comments would need a plan
if two "real" groups turn out to collide) and re-run `alembic upgrade head`.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0002'
down_revision: Union[str, Sequence[str], None] = '0001'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    conflicts = bind.execute(
        sa.text(
            """
            SELECT lower(name) AS name_lower, array_agg(id ORDER BY id) AS group_ids,
                   array_agg(name ORDER BY id) AS names
            FROM groups
            GROUP BY lower(name)
            HAVING count(*) > 1
            ORDER BY name_lower
            """
        )
    ).all()
    if conflicts:
        lines = [
            f"  - {row.name_lower!r}: group ids {list(row.group_ids)} (names: {list(row.names)})"
            for row in conflicts
        ]
        raise RuntimeError(
            "Refusing to add a unique index on groups.name: these existing groups "
            "have the same name (case-insensitively) and would violate it:\n"
            + "\n".join(lines)
            + "\n\nRename or otherwise resolve each conflict by hand, then re-run "
            "`alembic upgrade head`. Nothing has been changed."
        )

    op.create_index('uq_groups_name_lower', 'groups', [sa.literal_column('lower(name)')], unique=True)


def downgrade() -> None:
    op.drop_index('uq_groups_name_lower', table_name='groups')
