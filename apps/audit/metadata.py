def changed_fields(*field_names):
    return {"changed_fields": sorted(set(field_names))}


def status_transition(previous, current):
    return {"from": previous, "to": current}


def version(number):
    return {"version": number}


def returned_ids(*object_ids):
    return {"returned_ids": [str(object_id) for object_id in object_ids]}
