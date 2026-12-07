ACADEMIC_COURSES = (
    "BCA",
    "IMCA",
    "MCA",
    "B.Sc IT",
    "M.Sc IT",
    "B.Tech CE",
    "B.Tech IT",
)

ACADEMIC_DEPARTMENTS = (
    "Information Technology",
    "Computer Science",
    "Computer Applications",
    "Engineering",
)

ACADEMIC_SEMESTERS = tuple(range(1, 11))

ACADEMIC_DIVISIONS = ("A", "B", "C", "D", "E")


def normalize_academic_choice(value, choices):
    """Return the canonical option for a case-insensitive submitted value."""

    normalized_value = str(value or "").strip().casefold()

    for choice in choices:
        if str(choice).casefold() == normalized_value:
            return choice

    return None
