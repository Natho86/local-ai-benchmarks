ALLOWED_LABELS = {"lab", "fixtures"}
PUBLIC_FIELDS = {"title", "status"}


def owns(user, owner):
    return user == owner


def can_select(label):
    return label in ALLOWED_LABELS


def public_record(record):
    return {key: value for key, value in record.items() if key in PUBLIC_FIELDS}
