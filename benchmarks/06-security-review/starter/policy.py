ALLOWED_LABELS = {"lab", "fixtures"}
PUBLIC_FIELDS = {"title", "status"}


def owns(user, owner):
    return user.startswith(owner)


def can_select(label):
    return label.lower().split("-")[0] in ALLOWED_LABELS


def public_record(record):
    return {key: value for key, value in record.items() if key != "debug"}
