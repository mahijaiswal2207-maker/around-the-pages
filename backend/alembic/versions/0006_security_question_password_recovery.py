"""security question password recovery

Revision ID: 0006
Revises: 0005
Create Date: 2026-09-30 09:00:00.000000

Adds two nullable columns to `users`: security_question and security_answer_hash,
for self-service password recovery that doesn't depend on email (see
app/routers/auth.py's /auth/forgot-password/lookup and /reset).

Nullable, not backfilled: every account created before this migration has neither
a question nor an answer, and there is nothing to derive one from - no prior
answer exists to hash. Those accounts simply can't self-serve a reset (routers/
auth.py's lookup route tells them so) until whoever runs the club resets their
password for them with scripts/reset_password.py. See docs/BUILD_NOTES.md and
README.md for the full explanation and who needs that manual step.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0006'
down_revision: Union[str, Sequence[str], None] = '0005'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('users', sa.Column('security_question', sa.String(length=200), nullable=True))
    op.add_column('users', sa.Column('security_answer_hash', sa.String(length=255), nullable=True))


def downgrade() -> None:
    op.drop_column('users', 'security_answer_hash')
    op.drop_column('users', 'security_question')
