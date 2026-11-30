def validate_unique_genre_ids(ids: list[int]) -> list[int]:
    """Check that each genre ID appears only once.

    Args:
        ids: List of genre IDs. May be empty.

    Returns:
        list[int]: The same list in its original order.

    Raises:
        ValueError: If any ID appears more than once.
    """
    if len(ids) != len(set(ids)):
        raise ValueError("genre_ids must not contain duplicates")
    return ids
