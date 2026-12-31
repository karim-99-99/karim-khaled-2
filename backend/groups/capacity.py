"""A group holds at most 10 students. The server enforces the cap."""

GROUP_CAPACITY = 10


def group_is_full(group, incoming=1):
    current = group.student_links.count()
    return current + incoming > GROUP_CAPACITY


def capacity_error():
    return "المجموعة مكتملة. الحد 10 طلاب."
