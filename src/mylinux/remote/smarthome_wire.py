from __future__ import annotations

SIGN_IN_ON_PC = "Entre na conta Alexa pelo MyLinux no PC."


class ConnectionInputError(ValueError):
    pass


def field_out(field) -> dict:
    return {
        "name": field.name,
        "label": field.label,
        "kind": field.kind,
        "required": field.required,
        "choices": [{"value": value, "label": label} for value, label in field.choices],
        "placeholder": field.placeholder,
        "secret": field.secret,
    }


def kind_out(kind, sign_in_kind: str) -> dict:
    return {
        "kind": kind.kind,
        "title": kind.title,
        "signIn": kind.kind == sign_in_kind,
        "fields": [field_out(field) for field in kind.fields],
    }


def provider_out(provider, sign_in_kind: str) -> dict:
    return {
        "id": provider.id,
        "kind": provider.kind,
        "name": provider.name,
        "title": provider.title,
        "signIn": provider.kind == sign_in_kind,
        "needsSignIn": bool(getattr(provider, "needs_sign_in", False)),
    }


def connection_in(body: dict, sign_in_kind: str) -> tuple[str, dict[str, str]]:
    kind, values = body.get("kind"), body.get("values")
    if not isinstance(kind, str) or not kind:
        raise ConnectionInputError("falta o tipo de dispositivo")
    if kind == sign_in_kind:
        raise ConnectionInputError(SIGN_IN_ON_PC)
    if not isinstance(values, dict):
        raise ConnectionInputError("faltam os campos do dispositivo")
    return kind, {str(name): value.strip() for name, value in values.items() if isinstance(value, str)}
