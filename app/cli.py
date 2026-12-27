"""Administrative Flask CLI commands."""

from __future__ import annotations

import click
from flask import Flask
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.auth.services import normalize_email, normalize_phone
from app.auth.forms import RegistrationForm
from app.extensions import db
from app.models.user import Role, User


def register_commands(app: Flask) -> None:
    """Register commands that must not be exposed through public web forms."""

    @app.cli.command("create-authority")
    @click.option("--name", prompt="Full name")
    @click.option("--email", prompt="Email address")
    @click.option("--phone", prompt="Contact number")
    @click.password_option(confirmation_prompt=True)
    @click.option("--admin", is_flag=True, help="Create an administrator instead of an authority user.")
    def create_authority(name: str, email: str, phone: str, password: str, admin: bool) -> None:
        """Provision a privileged account outside public registration."""
        role = Role.ADMIN.value if admin else Role.AUTHORITY.value
        form = RegistrationForm(data={"full_name": name, "email": email, "phone": phone,
                                      "password": password, "confirm_password": password,
                                      "role": role}, meta={"csrf": False})
        form.role.choices = [role]
        if not form.validate():
            raise click.ClickException("Invalid account details: " + "; ".join(
                f"{field}: {', '.join(errors)}" for field, errors in form.errors.items()
            ))
        email = normalize_email(email)
        phone = normalize_phone(phone)
        if db.session.scalar(select(User.id).where((User.email == email) | (User.phone == phone))):
            raise click.ClickException("An account already uses that email address or contact number.")

        user = User(
            full_name=name.strip(),
            email=email,
            phone=phone,
            role=role,
        )
        user.set_password(password)
        db.session.add(user)
        try:
            db.session.commit()
        except IntegrityError as error:
            db.session.rollback()
            raise click.ClickException("Could not create the account. Check the email and phone for conflicts.") from error
        click.echo(f"Created {user.role} account for {user.email}.")
