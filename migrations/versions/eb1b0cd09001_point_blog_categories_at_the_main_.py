"""point blog categories at the main category table

Revision ID: eb1b0cd09001
Revises: 6f0124aef63a
Create Date: 2026-08-01 12:44:59.343014

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = 'eb1b0cd09001'
down_revision = '6f0124aef63a'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('blogs', schema=None) as batch_op:
        batch_op.drop_constraint(batch_op.f('blogs_blog_category_id_fkey'), type_='foreignkey')

    # Remap existing posts from the old blog-only category table onto the main
    # site-wide category table (also used by courses/tutor bookings), matching by
    # name where one exists; a blog-only label with no same-named main category
    # (e.g. "Career Advice") falls back to the lowest-id main category so every
    # post keeps a valid, non-null category. A single correlated-subquery UPDATE
    # so every row reads the original blog_category_id, not a partially-remapped one.
    op.execute(sa.text("""
        UPDATE blogs
        SET blog_category_id = COALESCE(
            (SELECT category.id FROM category, blog_category
             WHERE blog_category.blog_category_id = blogs.blog_category_id
               AND lower(category.name) = lower(blog_category.title)
             LIMIT 1),
            (SELECT MIN(id) FROM category)
        )
    """))

    op.drop_table('blog_category')
    with op.batch_alter_table('blogs', schema=None) as batch_op:
        batch_op.create_foreign_key(None, 'category', ['blog_category_id'], ['id'])


def downgrade():
    # Schema-only reversal — the original blog_category rows and each post's exact
    # pre-remap category are gone, so this recreates an empty blog_category table
    # rather than trying to (impossibly) reconstruct that data. Restoring the old FK
    # will fail if any blog row's blog_category_id doesn't already exist as a
    # blog_category_id here (true for any blog created after the upgrade ran).
    op.create_table('blog_category',
    sa.Column('blog_category_id', sa.INTEGER(), autoincrement=True, nullable=False),
    sa.Column('title', sa.VARCHAR(length=255), autoincrement=False, nullable=False),
    sa.Column('subtitle', sa.VARCHAR(length=255), autoincrement=False, nullable=True),
    sa.Column('slug', sa.VARCHAR(length=255), autoincrement=False, nullable=False),
    sa.Column('added_date', postgresql.TIMESTAMP(timezone=True), autoincrement=False, nullable=True),
    sa.PrimaryKeyConstraint('blog_category_id', name=op.f('blog_category_pkey')),
    sa.UniqueConstraint('slug', name=op.f('blog_category_slug_key'), postgresql_include=[], postgresql_nulls_not_distinct=False)
    )

    with op.batch_alter_table('blogs', schema=None) as batch_op:
        batch_op.drop_constraint(None, type_='foreignkey')
        batch_op.create_foreign_key(batch_op.f('blogs_blog_category_id_fkey'), 'blog_category', ['blog_category_id'], ['blog_category_id'])
