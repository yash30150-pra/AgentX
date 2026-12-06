"""Reject credential echoes in projected provider data before saving or returning."""


def contains_credential(value,credential):
    if not credential:return False
    if isinstance(value,str):return credential in value
    if isinstance(value,dict):
        return any(contains_credential(key,credential) or contains_credential(item,credential) for key,item in value.items())
    if isinstance(value,(tuple,list)):
        return any(contains_credential(item,credential) for item in value)
    return False
