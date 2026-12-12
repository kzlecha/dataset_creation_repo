from re import sub


def _convert_to_snake_case(name: str) -> str:
    """
    Convert a string to snakecase by replacing spaces, and hyphens
    with underscores and converting all letters to lowercase
    """
    s = sub(r"[\s\-]+", "_", name)
    return s.strip("_").lower()
