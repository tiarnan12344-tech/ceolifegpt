import pytest

from backend.data.github_research import parse_repo


@pytest.mark.parametrize(
    "input_value, expected",
    [
        ("owner/name", ("owner", "name", "https://github.com/owner/name")),
        (
            "https://github.com/Significant-Gravitas/AutoGPT",
            (
                "Significant-Gravitas",
                "AutoGPT",
                "https://github.com/Significant-Gravitas/AutoGPT",
            ),
        ),
        (
            "https://github.com/owner/name.git",
            ("owner", "name", "https://github.com/owner/name"),
        ),
        (
            "https://github.com/owner/name/",
            ("owner", "name", "https://github.com/owner/name"),
        ),
        (
            "http://github.com/owner/name",
            ("owner", "name", "https://github.com/owner/name"),
        ),
    ],
)
def test_parse_repo_accepts_valid_forms(input_value, expected):
    assert parse_repo(input_value) == expected


@pytest.mark.parametrize(
    "bad",
    [
        "",
        "   ",
        "just-a-name",
        "owner/name/extra",
        "https://gitlab.com/owner/name",
        "https://github.com/owner",
        "https://github.com//name",
        "ftp://github.com/owner/name",
        "owner/name?evil=1",
        "../etc/passwd",
    ],
)
def test_parse_repo_rejects_invalid(bad):
    with pytest.raises(ValueError):
        parse_repo(bad)
