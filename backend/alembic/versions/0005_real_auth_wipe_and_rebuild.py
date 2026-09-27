"""real auth: email/password accounts, wipe and rebuild

Revision ID: 0005
Revises: 0004
Create Date: 2026-09-27 09:00:00.000000

This round replaces the name-only join flow with real email/password accounts
(see app/routers/auth.py, app/deps.py). `users.email`/`hashed_password` are
required, non-nullable columns - there is no sane way to backfill them for
whatever name-only accounts already exist (there is no email to invent), and the
task this migration ships for was explicit that existing data does not need to
survive it: "Drop and recreate all tables fresh."

So, unlike every migration before this one, upgrade() does not ALTER anything -
it drops every existing table (and the pick_status enum) and recreates the whole
schema fresh, `users` included, exactly matching the current app/models.py. This
also drops book_picks/comments/member_progress/etc even though this round didn't
change their shape at all: they all have foreign keys onto `users`, which is
being dropped and recreated, so they have to go and come back too.

downgrade() is the reverse: drop everything this migration created, and recreate
the exact pre-auth (0001+0002+0003+0004) schema byte-for-byte, so `alembic
downgrade -1` followed by `upgrade head` round-trips cleanly, same as every
earlier migration in this project. It is, deliberately, just as data-destroying
as upgrade() is - there is no path back to name-only users from real accounts
either, and downgrading in a real deployment should be treated as "restore from
a backup taken before this migration ran," not "run this and keep today's data."
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = '0005'
down_revision: Union[str, Sequence[str], None] = '0004'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Drop every existing table (children before parents) and the pick_status
    enum, then recreate the full schema fresh from current app/models.py."""
    op.drop_table('votes')
    op.drop_table('highlights')
    op.drop_table('member_progress')
    op.drop_table('comments')
    op.drop_table('nominations')
    op.drop_table('group_members')
    op.drop_table('book_picks')
    op.drop_table('users')
    op.drop_table('groups')
    op.drop_table('books')
    # Autogenerate doesn't drop native Postgres enum types on its own (see 0001's
    # downgrade for the same note) - without this, recreating book_picks below
    # fails with "type pick_status already exists".
    op.execute("DROP TYPE pick_status")

    # --- Recreate, parents before children -----------------------------------
    op.create_table('books',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('title', sa.String(length=500), nullable=False),
    sa.Column('author', sa.String(length=500), nullable=False),
    sa.Column('cover_url', sa.String(length=500), nullable=True),
    sa.Column('total_pages', sa.Integer(), nullable=True),
    sa.Column('open_library_id', sa.String(length=64), nullable=True),
    sa.CheckConstraint('total_pages IS NULL OR total_pages > 0', name='ck_books_pages_positive'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('open_library_id')
    )
    op.create_table('groups',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('name', sa.String(length=120), nullable=False),
    sa.Column('invite_code', sa.String(length=16), nullable=False),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_groups_invite_code'), 'groups', ['invite_code'], unique=True)
    op.create_index('uq_groups_name_lower', 'groups', [sa.literal_column('lower(name)')], unique=True)
    op.create_table('users',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('email', sa.String(length=320), nullable=False),
    sa.Column('hashed_password', sa.String(length=255), nullable=False),
    sa.Column('name', sa.String(length=80), nullable=False),
    sa.Column('avatar_url', sa.String(length=500), nullable=True),
    sa.Column('email_verified', sa.Boolean(), server_default='false', nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('id')
    )
    # unique=True *and* index=True on the model (see app/models.py's User.email)
    # means one unique index, not an index plus a separate UniqueConstraint - same
    # shape 0001 already used for groups.invite_code above. Getting this wrong
    # (a stray sa.UniqueConstraint('email') here) is exactly the kind of drift
    # `alembic check` caught when first testing this migration.
    op.create_index(op.f('ix_users_email'), 'users', ['email'], unique=True)
    op.create_table('email_verification_tokens',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('token', sa.String(length=64), nullable=False),
    sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_email_verification_tokens_user_id'), 'email_verification_tokens', ['user_id'], unique=False)
    op.create_index(op.f('ix_email_verification_tokens_token'), 'email_verification_tokens', ['token'], unique=True)
    op.create_table('password_reset_tokens',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('token', sa.String(length=64), nullable=False),
    sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_password_reset_tokens_user_id'), 'password_reset_tokens', ['user_id'], unique=False)
    op.create_index(op.f('ix_password_reset_tokens_token'), 'password_reset_tokens', ['token'], unique=True)
    # Explicit create, checkfirst=True: op.create_table's implicit "create this
    # enum type if the column needs one" only fires the first time a given name is
    # ever used against this connection - it doesn't re-fire for a name that
    # existed earlier in the same migration and was just dropped above. Verified
    # by hitting exactly that ("type pick_status does not exist") with the plain
    # sa.Enum(...) column below before adding this. create_type=False on the
    # column then stops SQLAlchemy from *also* trying to create it a second time.
    postgresql.ENUM('current', 'past', 'nominated', name='pick_status').create(op.get_bind(), checkfirst=True)
    op.create_table('book_picks',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('group_id', sa.Integer(), nullable=False),
    sa.Column('book_id', sa.Integer(), nullable=False),
    sa.Column('status', postgresql.ENUM('current', 'past', 'nominated', name='pick_status', create_type=False), nullable=False),
    sa.Column('started_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('finished_at', sa.DateTime(timezone=True), nullable=True),
    sa.ForeignKeyConstraint(['book_id'], ['books.id'], ),
    sa.ForeignKeyConstraint(['group_id'], ['groups.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_book_picks_group_id'), 'book_picks', ['group_id'], unique=False)
    op.create_table('group_members',
    sa.Column('group_id', sa.Integer(), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('joined_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['group_id'], ['groups.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('group_id', 'user_id')
    )
    op.create_table('nominations',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('group_id', sa.Integer(), nullable=False),
    sa.Column('book_id', sa.Integer(), nullable=False),
    sa.Column('nominated_by', sa.Integer(), nullable=False),
    sa.ForeignKeyConstraint(['book_id'], ['books.id'], ),
    sa.ForeignKeyConstraint(['group_id'], ['groups.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['nominated_by'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('group_id', 'book_id', name='uq_nominations_group_book')
    )
    op.create_table('comments',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('pick_id', sa.Integer(), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('content', sa.Text(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('spoiler_flag', sa.Boolean(), server_default='false', nullable=False),
    sa.Column('author_page_at_post', sa.Integer(), server_default='0', nullable=False),
    sa.ForeignKeyConstraint(['pick_id'], ['book_picks.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_comments_pick_id_created_at', 'comments', ['pick_id', 'created_at'], unique=False)
    op.create_table('member_progress',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('pick_id', sa.Integer(), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('current_page', sa.Integer(), server_default='0', nullable=False),
    sa.Column('rating', sa.Integer(), nullable=True),
    sa.Column('thoughts_note', sa.Text(), server_default='', nullable=False),
    sa.Column('finished', sa.Boolean(), server_default='false', nullable=False),
    sa.Column('finished_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint('current_page >= 0', name='ck_member_progress_page_nonneg'),
    sa.CheckConstraint('rating IS NULL OR rating BETWEEN 1 AND 5', name='ck_member_progress_rating'),
    sa.ForeignKeyConstraint(['pick_id'], ['book_picks.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('pick_id', 'user_id', name='uq_member_progress_pick_user')
    )
    op.create_table('highlights',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('pick_id', sa.Integer(), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('image_url', sa.String(length=1000), nullable=False),
    sa.Column('caption', sa.String(length=2000), nullable=True),
    sa.Column('page_number', sa.Integer(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint('page_number IS NULL OR page_number > 0', name='ck_highlights_page_positive'),
    sa.ForeignKeyConstraint(['pick_id'], ['book_picks.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_highlights_pick_id_created_at', 'highlights', ['pick_id', 'created_at'], unique=False)
    op.create_table('votes',
    sa.Column('nomination_id', sa.Integer(), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.ForeignKeyConstraint(['nomination_id'], ['nominations.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('nomination_id', 'user_id')
    )


def downgrade() -> None:
    """Drop the real-auth schema and recreate the exact pre-0005 (name-only-user)
    schema, i.e. 0001+0002+0003+0004's combined result, byte-for-byte."""
    op.drop_table('votes')
    op.drop_table('highlights')
    op.drop_table('member_progress')
    op.drop_table('comments')
    op.drop_table('nominations')
    op.drop_table('group_members')
    op.drop_table('book_picks')
    op.drop_index(op.f('ix_password_reset_tokens_token'), table_name='password_reset_tokens')
    op.drop_index(op.f('ix_password_reset_tokens_user_id'), table_name='password_reset_tokens')
    op.drop_table('password_reset_tokens')
    op.drop_index(op.f('ix_email_verification_tokens_token'), table_name='email_verification_tokens')
    op.drop_index(op.f('ix_email_verification_tokens_user_id'), table_name='email_verification_tokens')
    op.drop_table('email_verification_tokens')
    op.drop_index(op.f('ix_users_email'), table_name='users')
    op.drop_table('users')
    op.drop_index('uq_groups_name_lower', table_name='groups')
    op.drop_index(op.f('ix_groups_invite_code'), table_name='groups')
    op.drop_table('groups')
    op.drop_table('books')
    op.execute("DROP TYPE pick_status")

    op.create_table('books',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('title', sa.String(length=500), nullable=False),
    sa.Column('author', sa.String(length=500), nullable=False),
    sa.Column('cover_url', sa.String(length=500), nullable=True),
    sa.Column('total_pages', sa.Integer(), nullable=True),
    sa.Column('open_library_id', sa.String(length=64), nullable=True),
    sa.CheckConstraint('total_pages IS NULL OR total_pages > 0', name='ck_books_pages_positive'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('open_library_id')
    )
    op.create_table('groups',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('name', sa.String(length=120), nullable=False),
    sa.Column('invite_code', sa.String(length=16), nullable=False),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_groups_invite_code'), 'groups', ['invite_code'], unique=True)
    op.create_index('uq_groups_name_lower', 'groups', [sa.literal_column('lower(name)')], unique=True)
    op.create_table('users',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('name', sa.String(length=80), nullable=False),
    sa.Column('avatar_url', sa.String(length=500), nullable=True),
    sa.PrimaryKeyConstraint('id')
    )
    postgresql.ENUM('current', 'past', 'nominated', name='pick_status').create(op.get_bind(), checkfirst=True)
    op.create_table('book_picks',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('group_id', sa.Integer(), nullable=False),
    sa.Column('book_id', sa.Integer(), nullable=False),
    sa.Column('status', postgresql.ENUM('current', 'past', 'nominated', name='pick_status', create_type=False), nullable=False),
    sa.Column('started_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('finished_at', sa.DateTime(timezone=True), nullable=True),
    sa.ForeignKeyConstraint(['book_id'], ['books.id'], ),
    sa.ForeignKeyConstraint(['group_id'], ['groups.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_book_picks_group_id'), 'book_picks', ['group_id'], unique=False)
    op.create_table('group_members',
    sa.Column('group_id', sa.Integer(), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('joined_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['group_id'], ['groups.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('group_id', 'user_id')
    )
    op.create_table('nominations',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('group_id', sa.Integer(), nullable=False),
    sa.Column('book_id', sa.Integer(), nullable=False),
    sa.Column('nominated_by', sa.Integer(), nullable=False),
    sa.ForeignKeyConstraint(['book_id'], ['books.id'], ),
    sa.ForeignKeyConstraint(['group_id'], ['groups.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['nominated_by'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('group_id', 'book_id', name='uq_nominations_group_book')
    )
    op.create_table('comments',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('pick_id', sa.Integer(), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('content', sa.Text(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('spoiler_flag', sa.Boolean(), server_default='false', nullable=False),
    sa.Column('author_page_at_post', sa.Integer(), server_default='0', nullable=False),
    sa.ForeignKeyConstraint(['pick_id'], ['book_picks.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_comments_pick_id_created_at', 'comments', ['pick_id', 'created_at'], unique=False)
    op.create_table('member_progress',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('pick_id', sa.Integer(), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('current_page', sa.Integer(), server_default='0', nullable=False),
    sa.Column('rating', sa.Integer(), nullable=True),
    sa.Column('thoughts_note', sa.Text(), server_default='', nullable=False),
    sa.Column('finished', sa.Boolean(), server_default='false', nullable=False),
    sa.Column('finished_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint('current_page >= 0', name='ck_member_progress_page_nonneg'),
    sa.CheckConstraint('rating IS NULL OR rating BETWEEN 1 AND 5', name='ck_member_progress_rating'),
    sa.ForeignKeyConstraint(['pick_id'], ['book_picks.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('pick_id', 'user_id', name='uq_member_progress_pick_user')
    )
    op.create_table('highlights',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('pick_id', sa.Integer(), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('image_url', sa.String(length=1000), nullable=False),
    sa.Column('caption', sa.String(length=2000), nullable=True),
    sa.Column('page_number', sa.Integer(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint('page_number IS NULL OR page_number > 0', name='ck_highlights_page_positive'),
    sa.ForeignKeyConstraint(['pick_id'], ['book_picks.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_highlights_pick_id_created_at', 'highlights', ['pick_id', 'created_at'], unique=False)
    op.create_table('votes',
    sa.Column('nomination_id', sa.Integer(), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.ForeignKeyConstraint(['nomination_id'], ['nominations.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('nomination_id', 'user_id')
    )
