import click
from flask.cli import with_appcontext

from app import create_app, db
from app.models import Admin

app = create_app()


@app.cli.command("db-init")
@with_appcontext
def db_init():
    """Initialize database tables."""
    db.create_all()
    click.echo("Database initialized.")


@app.cli.command("seed-admin")
@click.option("--username", prompt=True)
@click.option("--password", prompt=True, hide_input=True, confirmation_prompt=True)
@with_appcontext
def seed_admin(username, password):
    """Create an initial admin user."""
    if Admin.query.filter_by(username=username).first():
        click.echo("Admin already exists.")
        return
    admin = Admin(username=username)
    admin.set_password(password)
    db.session.add(admin)
    db.session.commit()
    click.echo(f"Admin '{username}' created.")


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)

